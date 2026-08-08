"""Scrape job dispatching with persistent state and a development fallback."""

from __future__ import annotations

import os
import random
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from loguru import logger

from saas_db import (
    claim_scrape_job,
    get_scrape_job,
    update_scrape_job,
)
from governance import (
    JITTER_MAX_SECONDS,
    JITTER_MIN_SECONDS,
    GovernancePause,
    acquire_access,
    egress_ip_key,
    get_scrape_observation,
    proxy_key_for,
    record_scrape_outcome,
    release_access,
    target_url_for,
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
_ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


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
    clean = _ANSI_ESCAPE.sub("", error or "").strip()
    return (clean or "Scraper failed")[-2000:]


def _clean_process_error(error: str) -> str:
    """Keep the actionable scraper message instead of persisting a full traceback."""
    clean = _ANSI_ESCAPE.sub("", error or "")
    lines = [line.strip() for line in clean.splitlines() if line.strip()]
    markers = (
        "failed:",
        "no video",
        "captcha",
        "verify you are human",
        "security verification",
        "login",
        "403",
        "429",
        "timed out",
    )
    for line in reversed(lines):
        lowered = line.lower()
        if any(marker in lowered for marker in markers):
            return _truncate_error(line)
    return _truncate_error(clean)


def _parse_saved_count(output: str) -> int | None:
    """Read the crawler's saved count from either legacy log format."""
    patterns = (
        r"Saved\s+(\d+)(?:/\d+)?\s+videos",
        r"(\d+)\s+videos\s+saved",
    )
    for pattern in patterns:
        match = re.search(pattern, output or "", re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def mark_scrape_job_failed(job_id: str, error: str) -> bool:
    """Persist a failure without overwriting a user cancellation."""
    return update_scrape_job(
        job_id,
        expected_states=("running",),
        state="failed",
        error=_truncate_error(error),
        finished_at=_now(),
    )


def mark_scrape_job_paused(job_id: str, reason: str, resume_at: datetime | None = None) -> bool:
    """Persist a governance pause without allowing Celery to retry it."""
    return update_scrape_job(
        job_id,
        expected_states=("running",),
        state="paused",
        error=_truncate_error(reason),
        governance_reason=_truncate_error(reason),
        resume_at=resume_at,
        finished_at=_now(),
    )


def _failure_signals(job_id: str, error: str) -> set[str]:
    observation = get_scrape_observation(job_id)
    signals = set(observation.get("signals") or [])
    lowered = (error or "").lower()
    if "403" in lowered:
        signals.add("http_403")
    if "429" in lowered:
        signals.add("http_429")
    if any(token in lowered for token in ("captcha", "verify you are human", "security verification")):
        signals.add("challenge")
    if "/login" in lowered or "login page" in lowered:
        signals.add("login_page")
    if "no video" in lowered or "saved 0" in lowered or "empty data" in lowered:
        signals.add("empty_data")
    return signals


def _record_failure(job: dict, error: str) -> dict:
    signals = _failure_signals(str(job["id"]), error)
    try:
        return record_scrape_outcome(
            job_id=str(job["id"]),
            target_url=str(job.get("target_url") or ""),
            platform="tiktok",
            ip_key=str(job.get("ip_key") or "direct"),
            proxy_key=str(job.get("proxy_key") or "direct"),
            success=False,
            result_count=0,
            signals=signals,
            error=error,
        )
    except Exception:
        logger.exception("Unable to record scrape failure governance for job {}", job["id"])
        return {"opened": False, "resume_at": None, "reason": ",".join(sorted(signals))}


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
    admission = None
    job["target_url"] = target_url_for(job["mode"], job["region"], job["keyword"])
    job["ip_key"] = egress_ip_key()
    job["proxy_key"] = proxy_key_for(job.get("proxy", ""))
    try:
        admission = acquire_access(
            job_id=str(job["id"]),
            workspace_id=str(job["workspace_id"]),
            mode=job["mode"],
            region=job["region"],
            keyword=job["keyword"],
            proxy=job.get("proxy", ""),
            requested_count=int(job["count"]),
        )
        if admission.cached_result_count is not None:
            update_scrape_job(
                job_id,
                expected_states=("running",),
                state="completed",
                result_count=admission.cached_result_count,
                finished_at=_now(),
            )
            logger.info(
                "Scrape job {} served from target cache with {} saved videos",
                job_id,
                admission.cached_result_count,
            )
            return

        if JITTER_MAX_SECONDS > 0:
            time.sleep(random.uniform(JITTER_MIN_SECONDS, JITTER_MAX_SECONDS))
        python_executable = get_crawler_python()
        cmd = [str(python_executable), "main.py", job["mode"]]
        if job["mode"] == "search" and job["keyword"]:
            cmd.extend(["--keyword", job["keyword"]])
        if job["region"]:
            cmd.extend(["--region", job["region"]])
        cmd.extend(["--count", str(job["count"])])
        if job.get("proxy"):
            cmd.extend(["--proxy", job["proxy"]])

        child_env = os.environ.copy()
        child_env.update(
            {
                "SCRAPE_JOB_ID": str(job["id"]),
                "SCRAPE_PLATFORM": "tiktok",
                "SCRAPE_TARGET_URL": job["target_url"],
                "CRAWL_EGRESS_IP": job["ip_key"],
            }
        )

        process = subprocess.Popen(
            cmd,
            cwd=str(CRAWLER_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=child_env,
        )
        with ACTIVE_PROCESS_LOCK:
            ACTIVE_PROCESSES[job_id] = process
        stdout, stderr = process.communicate(timeout=SCRAPE_JOB_TIMEOUT_SECONDS)

        latest_job = get_scrape_job(job_id)
        if latest_job and latest_job["state"] == "canceled":
            logger.info("Scrape job {} was canceled", job_id)
            return
        if process.returncode != 0:
            error = _clean_process_error(stderr) or f"return code: {process.returncode}"
            raise ScrapeJobError(error)

        output = "\n".join((stdout or "", stderr or ""))
        saved = _parse_saved_count(output)
        if saved is None:
            raise ScrapeJobError("Scraper exited without reporting a saved video count")
        if saved == 0:
            raise ScrapeJobError("Scraper completed but saved 0 videos")
        record_scrape_outcome(
            job_id=str(job["id"]),
            target_url=job["target_url"],
            platform="tiktok",
            ip_key=job["ip_key"],
            proxy_key=job["proxy_key"],
            success=True,
            result_count=saved,
        )
        updated = update_scrape_job(
            job_id,
            expected_states=("running",),
            state="completed",
            result_count=saved,
            finished_at=_now(),
        )
        if updated:
            logger.info("Scrape job {} completed with {} saved videos", job_id, saved)
    except GovernancePause as exc:
        mark_scrape_job_paused(job_id, exc.reason, exc.resume_at)
        logger.warning("Scrape job {} paused by governance: {}", job_id, exc.reason)
    except subprocess.TimeoutExpired:
        _stop_process(process)
        error = f"Scraper timed out after {SCRAPE_JOB_TIMEOUT_SECONDS} seconds"
        outcome = _record_failure(job, error)
        if outcome.get("opened"):
            mark_scrape_job_paused(job_id, error, outcome.get("resume_at"))
        else:
            mark_scrape_job_failed(job_id, error)
            if raise_on_error:
                raise ScrapeJobError(error) from None
    except ScrapeJobError as exc:
        error = str(exc)
        outcome = _record_failure(job, error)
        if outcome.get("opened"):
            mark_scrape_job_paused(job_id, error, outcome.get("resume_at"))
        else:
            mark_scrape_job_failed(job_id, error)
            if raise_on_error:
                raise
    except Exception as exc:
        _stop_process(process)
        logger.exception("Scrape job {} failed", job_id)
        error = _truncate_error(str(exc))
        outcome = _record_failure(job, error)
        if outcome.get("opened"):
            mark_scrape_job_paused(job_id, error, outcome.get("resume_at"))
        else:
            mark_scrape_job_failed(job_id, error)
            if raise_on_error:
                raise ScrapeJobError(error) from exc
    finally:
        if admission and admission.acquired:
            try:
                release_access(job_id)
            except Exception:
                logger.exception("Unable to release scrape access lease for job {}", job_id)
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
