"""Celery task entrypoints for persistent scraper jobs."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "crawler"))

from celery_app import (  # noqa: E402
    CELERY_TASK_MAX_RETRIES,
    CELERY_TASK_RETRY_BACKOFF_MAX_SECONDS,
    CELERY_TASK_RETRY_BACKOFF_SECONDS,
    celery_app,
)
from jobs import (  # noqa: E402
    ScrapeJobError,
    mark_scrape_job_failed,
    requeue_scrape_job,
    run_scrape_job,
)
from saas_db import get_scrape_job  # noqa: E402


def _retry_delay(retry_number: int) -> int:
    delay = CELERY_TASK_RETRY_BACKOFF_SECONDS * (2**max(0, retry_number))
    return min(delay, CELERY_TASK_RETRY_BACKOFF_MAX_SECONDS)


if celery_app is not None:

    @celery_app.task(
        bind=True,
        acks_late=True,
        reject_on_worker_lost=True,
        max_retries=CELERY_TASK_MAX_RETRIES,
        name="tiktok_pulse.scrape_job",
    )
    def scrape_job_task(self, job_id: str) -> None:
        try:
            run_scrape_job(job_id, raise_on_error=True)
        except ScrapeJobError as exc:
            if self.request.retries >= CELERY_TASK_MAX_RETRIES:
                mark_scrape_job_failed(job_id, str(exc))
                raise

            if not requeue_scrape_job(job_id, str(exc)):
                latest = get_scrape_job(job_id)
                if latest and latest["state"] == "canceled":
                    return
                raise

            raise self.retry(
                exc=exc,
                countdown=_retry_delay(self.request.retries),
            ) from exc

else:

    class _UnavailableTask:
        def delay(self, job_id: str) -> None:
            raise RuntimeError(f"Celery is unavailable for job {job_id}")

    scrape_job_task = _UnavailableTask()
