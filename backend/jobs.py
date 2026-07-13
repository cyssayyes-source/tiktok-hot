"""Scrape job dispatching with a persistent database state and local fallback."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from loguru import logger

from saas_db import get_scrape_job, update_scrape_job


CRAWLER_DIR = Path(__file__).parent.parent / "crawler"
PYTHON_CANDIDATES = (
    CRAWLER_DIR / "venv" / "Scripts" / "python.exe",
    CRAWLER_DIR / "venv" / "Scripts" / "python",
    CRAWLER_DIR / "venv" / "bin" / "python",
    Path(sys.executable),
)
LOCAL_EXECUTOR = ThreadPoolExecutor(max_workers=max(1, int(os.getenv("LOCAL_JOB_WORKERS", "1"))))
ACTIVE_PROCESSES: dict[str, subprocess.Popen] = {}
ACTIVE_PROCESS_LOCK = threading.Lock()


def get_crawler_python() -> Path:
    for candidate in PYTHON_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("Crawler Python environment was not found")


def run_scrape_job(job_id: str) -> None:
    job = get_scrape_job(job_id)
    if not job:
        logger.error("Scrape job {} was not found", job_id)
        return
    if job["state"] != "queued":
        logger.info("Scrape job {} is already {}", job_id, job["state"])
        return
    process = None
    try:
        python_executable = get_crawler_python()
        update_scrape_job(job_id, state="running", started_at=datetime.now(timezone.utc), error=None)
        cmd = [str(python_executable), "main.py", job["mode"]]
        if job["mode"] == "search" and job["keyword"]:
            cmd.extend(["--keyword", job["keyword"]])
        if job["region"]:
            cmd.extend(["--region", job["region"]])
        cmd.extend(["--count", str(job["count"])])
        if job.get("proxy"):
            cmd.extend(["--proxy", job["proxy"]])

        process = subprocess.Popen(
            cmd,
            cwd=str(CRAWLER_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        with ACTIVE_PROCESS_LOCK:
            ACTIVE_PROCESSES[job_id] = process
        stdout, stderr = process.communicate(timeout=600)
        with ACTIVE_PROCESS_LOCK:
            ACTIVE_PROCESSES.pop(job_id, None)

        latest_job = get_scrape_job(job_id)
        if latest_job and latest_job["state"] == "canceled":
            logger.info("Scrape job {} was canceled", job_id)
            return
        if process.returncode != 0:
            error = stderr.strip()[-1000:] or f"return code: {process.returncode}"
            update_scrape_job(
                job_id,
                state="failed",
                error=error,
                finished_at=datetime.now(timezone.utc),
            )
            logger.error("Scrape job {} failed: {}", job_id, error)
            return

        output = "\n".join((stdout or "", stderr or ""))
        saved_match = re.search(r"Saved\s+(\d+)(?:/\d+)?\s+videos", output, re.IGNORECASE)
        saved = int(saved_match.group(1)) if saved_match else 0
        update_scrape_job(
            job_id,
            state="completed",
            result_count=saved,
            finished_at=datetime.now(timezone.utc),
        )
        logger.info("Scrape job {} completed with {} saved videos", job_id, saved)
    except subprocess.TimeoutExpired:
        if process is not None:
            process.kill()
            process.communicate()
        with ACTIVE_PROCESS_LOCK:
            ACTIVE_PROCESSES.pop(job_id, None)
        if (get_scrape_job(job_id) or {}).get("state") == "canceled":
            return
        update_scrape_job(
            job_id,
            state="failed",
            error="Scraper timed out after 600 seconds",
            finished_at=datetime.now(timezone.utc),
        )
    except Exception as exc:
        with ACTIVE_PROCESS_LOCK:
            ACTIVE_PROCESSES.pop(job_id, None)
        logger.exception("Scrape job {} failed", job_id)
        if (get_scrape_job(job_id) or {}).get("state") != "canceled":
            update_scrape_job(
                job_id,
                state="failed",
                error=str(exc)[-1000:],
                finished_at=datetime.now(timezone.utc),
            )


def cancel_local_job(job_id: str) -> None:
    with ACTIVE_PROCESS_LOCK:
        process = ACTIVE_PROCESSES.get(job_id)
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def dispatch_scrape(job_id: str) -> str:
    """Use Celery when configured, otherwise keep local development functional."""
    broker_url = os.getenv("CELERY_BROKER_URL", "").strip()
    if broker_url:
        try:
            from tasks import scrape_job_task

            scrape_job_task.delay(job_id)
            return "celery"
        except ImportError:
            logger.warning("CELERY_BROKER_URL is set but Celery is not installed; using local worker")
        except Exception:
            logger.exception("Failed to enqueue scrape job in Celery; using local worker")
    LOCAL_EXECUTOR.submit(run_scrape_job, job_id)
    return "local"
