"""Scrape job dispatching with persistent state and a development fallback."""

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

from saas_db import (
    claim_scrape_job,
    get_scrape_job,
    update_scrape_job,
)


APP_ENV = os.getenv("APP_ENV", "development").lower()
CRAWLER_DIR = Path(__file__).parent.parent / "crawler"
PYTHON_CANDIDATES = (
    CRAWLER_DIR / "venv" / "Scripts" / "python.exe",
    CRAWLER_DIR / "venv" / "Scripts" / "python",
    CRAWLER_DIR / "venv" / "bin" / "python",
    Path(sys.executable),
)


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be greater than zero")
    return value


SCRAPE_JOB_TIMEOUT_SECONDS = _positive_int("SCRAPE_JOB_TIMEOUT_SECONDS", 600)
CELERY_TASK_TIME_LIMIT_SECONDS = _positive_int(
    "CELERY_TASK_TIME_LIMIT_SECONDS", SCRAPE_JOB_TIMEOUT_SECONDS + 60
)
SCRAPE_JOB_STALE_SECONDS = _positive_int(
    "SCRAPE_JOB_STALE_SECONDS", CELERY_TASK_TIME_LIMIT_SECONDS + 30
)
if CELERY_TASK_TIME_LIMIT_SECONDS <= SCRAPE_JOB_TIMEOUT_SECONDS:
    raise RuntimeError("CELERY_TASK_TIME_LIMIT_SECONDS must exceed SCRAPE_JOB_TIMEOUT_SECONDS")
if SCRAPE_JOB_STALE_SECONDS < CELERY_TASK_TIME_LIMIT_SECONDS:
    raise RuntimeError("SCRAPE_JOB_STALE_SECONDS must be at least the Celery hard time limit")

LOCAL_EXECUTOR = ThreadPoolExecutor(max_workers=_positive_int("LOCAL_JOB_WORKERS", 1))
ACTIVE_PROCESSES: dict[str, subprocess.Popen] = {}
ACTIVE_PROCESS_LOCK = threading.Lock()


class ScrapeJobError(RuntimeError):
    """A scraper failure that can be retried by Celery."""


class ProductionQueueUnavailable(RuntimeError):
    """Raised instead of silently switching a production request to local work."""


def get_crawler_python() -> Path:
    for candidate in PYTHON_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("Crawler Python environment was not found")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _truncate_error(error: str) -> str:
    return (error or "Scraper failed").strip()[-2000:]


def mark_scrape_job_failed(job_id: str, error: str) -> bool:
    """Persist a failure without overwriting a user cancellation."""
    return update_scrape_job(
        job_id,
        expected_states=("running",),
        state="failed",
        error=_truncate_error(error),
        finished_at=_now(),
    )


def requeue_scrape_job(job_id: str, error: str) -> bool:
    """Move a failed attempt back to queued before Celery retries it."""
    return update_scrape_job(
        job_id,
        expected_states=("failed",),
        state="queued",
        error=_truncate_error(error),
        finished_at=None,
    )


def _stop_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.kill()
    try:
        process.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        process.terminate()
        process.wait(timeout=5)


def run_scrape_job(job_id: str, *, raise_on_error: bool = False) -> None:
    """Run one scraper attempt with an atomic claim and persisted terminal state."""
    job = claim_scrape_job(job_id, SCRAPE_JOB_STALE_SECONDS)
    if not job:
        latest = get_scrape_job(job_id)
        if latest:
            logger.info("Scrape job {} is already {}", job_id, latest["state"])
        else:
            logger.error("Scrape job {} was not found", job_id)
        return

    process = None
    try:
        python_executable = get_crawler_python()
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
        stdout, stderr = process.communicate(timeout=SCRAPE_JOB_TIMEOUT_SECONDS)

        latest_job = get_scrape_job(job_id)
        if latest_job and latest_job["state"] == "canceled":
            logger.info("Scrape job {} was canceled", job_id)
            return
        if process.returncode != 0:
            error = stderr.strip()[-2000:] or f"return code: {process.returncode}"
            raise ScrapeJobError(error)

        output = "\n".join((stdout or "", stderr or ""))
        saved_match = re.search(r"Saved\s+(\d+)(?:/\d+)?\s+videos", output, re.IGNORECASE)
        saved = int(saved_match.group(1)) if saved_match else 0
        updated = update_scrape_job(
            job_id,
            expected_states=("running",),
            state="completed",
            result_count=saved,
            finished_at=_now(),
        )
        if updated:
            logger.info("Scrape job {} completed with {} saved videos", job_id, saved)
    except subprocess.TimeoutExpired:
        _stop_process(process)
        error = f"Scraper timed out after {SCRAPE_JOB_TIMEOUT_SECONDS} seconds"
        mark_scrape_job_failed(job_id, error)
        if raise_on_error:
            raise ScrapeJobError(error) from None
    except ScrapeJobError as exc:
        mark_scrape_job_failed(job_id, str(exc))
        if raise_on_error:
            raise
    except Exception as exc:
        _stop_process(process)
        logger.exception("Scrape job {} failed", job_id)
        error = _truncate_error(str(exc))
        mark_scrape_job_failed(job_id, error)
        if raise_on_error:
            raise ScrapeJobError(error) from exc
    finally:
        with ACTIVE_PROCESS_LOCK:
            ACTIVE_PROCESSES.pop(job_id, None)


def cancel_local_job(job_id: str) -> None:
    with ACTIVE_PROCESS_LOCK:
        process = ACTIVE_PROCESSES.get(job_id)
    _stop_process(process)


def _local_fallback(job_id: str) -> str:
    if APP_ENV == "production":
        raise ProductionQueueUnavailable(
            "Celery is required in production; configure CELERY_BROKER_URL and run a worker"
        )
    logger.warning(
        "Dispatching scrape job {} to the local development executor. "
        "This mode is single-process only and is not suitable for production.",
        job_id,
    )
    LOCAL_EXECUTOR.submit(run_scrape_job, job_id)
    return "local"


def dispatch_scrape(job_id: str) -> str:
    """Use Celery when configured; only development may use the local fallback."""
    broker_url = os.getenv("CELERY_BROKER_URL", "").strip()
    if not broker_url:
        return _local_fallback(job_id)

    try:
        from tasks import scrape_job_task

        scrape_job_task.delay(job_id)
        return "celery"
    except Exception as exc:
        if APP_ENV == "production":
            raise ProductionQueueUnavailable(
                "Celery could not enqueue the scrape job; production fallback is disabled"
            ) from exc
        logger.warning("Celery enqueue failed; using the local development executor: {}", exc)
        return _local_fallback(job_id)
