"""Celery configuration and production dependency checks."""

from __future__ import annotations

import os
from typing import Any

from loguru import logger


APP_ENV = os.getenv("APP_ENV", "development").lower()
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "").strip()
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "").strip()


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be greater than zero")
    return value


def _nonnegative_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if value < 0:
        raise RuntimeError(f"{name} must not be negative")
    return value


SCRAPE_JOB_TIMEOUT_SECONDS = _positive_int("SCRAPE_JOB_TIMEOUT_SECONDS", 600)
CELERY_TASK_SOFT_TIME_LIMIT_SECONDS = _positive_int(
    "CELERY_TASK_SOFT_TIME_LIMIT_SECONDS", SCRAPE_JOB_TIMEOUT_SECONDS + 15
)
CELERY_TASK_TIME_LIMIT_SECONDS = _positive_int(
    "CELERY_TASK_TIME_LIMIT_SECONDS", SCRAPE_JOB_TIMEOUT_SECONDS + 60
)
CELERY_TASK_MAX_RETRIES = _nonnegative_int("CELERY_TASK_MAX_RETRIES", 3)
CELERY_TASK_RETRY_BACKOFF_SECONDS = _positive_int("CELERY_TASK_RETRY_BACKOFF_SECONDS", 5)
CELERY_TASK_RETRY_BACKOFF_MAX_SECONDS = _positive_int(
    "CELERY_TASK_RETRY_BACKOFF_MAX_SECONDS", 60
)
if CELERY_TASK_SOFT_TIME_LIMIT_SECONDS <= SCRAPE_JOB_TIMEOUT_SECONDS:
    raise RuntimeError("CELERY_TASK_SOFT_TIME_LIMIT_SECONDS must exceed SCRAPE_JOB_TIMEOUT_SECONDS")
if CELERY_TASK_TIME_LIMIT_SECONDS <= CELERY_TASK_SOFT_TIME_LIMIT_SECONDS:
    raise RuntimeError("CELERY_TASK_TIME_LIMIT_SECONDS must exceed the soft time limit")


try:
    from celery import Celery
except ImportError as exc:  # Local development can use the persistent thread fallback.
    celery_app = None
    CELERY_UNAVAILABLE_REASON = "Celery is not installed"
    _CELERY_IMPORT_ERROR: Exception | None = exc
else:
    _CELERY_IMPORT_ERROR = None
    if not CELERY_BROKER_URL:
        celery_app = None
        CELERY_UNAVAILABLE_REASON = "CELERY_BROKER_URL is not configured"
    else:
        celery_app = Celery(
            "tiktok_pulse",
            broker=CELERY_BROKER_URL,
            backend=CELERY_RESULT_BACKEND or None,
        )
        celery_app.conf.update(
            task_acks_late=True,
            task_reject_on_worker_lost=True,
            task_track_started=True,
            task_time_limit=CELERY_TASK_TIME_LIMIT_SECONDS,
            task_soft_time_limit=CELERY_TASK_SOFT_TIME_LIMIT_SECONDS,
            worker_prefetch_multiplier=1,
            task_default_retry_delay=CELERY_TASK_RETRY_BACKOFF_SECONDS,
            task_always_eager=False,
        )
        CELERY_UNAVAILABLE_REASON = ""


def validate_production_celery() -> None:
    """Fail startup rather than allowing production to silently run locally."""
    if APP_ENV != "production":
        return
    if celery_app is None:
        reason = CELERY_UNAVAILABLE_REASON or "Celery is unavailable"
        raise RuntimeError(
            f"Production requires a configured Celery broker: {reason}. "
            "Set CELERY_BROKER_URL and install the backend dependencies."
        )
    try:
        with celery_app.connection_for_read() as connection:
            connection.ensure_connection(max_retries=1)
    except Exception as exc:
        raise RuntimeError(
            "Production Celery broker is unreachable; startup is refusing a local fallback"
        ) from exc
    logger.info("Production Celery broker validated")


def celery_runtime_info() -> dict[str, Any]:
    return {
        "configured": bool(CELERY_BROKER_URL),
        "available": celery_app is not None,
        "reason": CELERY_UNAVAILABLE_REASON,
        "max_retries": CELERY_TASK_MAX_RETRIES,
        "task_timeout_seconds": CELERY_TASK_TIME_LIMIT_SECONDS,
    }
