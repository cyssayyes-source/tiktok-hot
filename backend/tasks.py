"""Celery task entrypoints."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "crawler"))

from celery_app import celery_app
from jobs import run_scrape_job


if celery_app is not None:

    @celery_app.task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
    def scrape_job_task(self, job_id: str) -> None:
        run_scrape_job(job_id)

else:

    class _UnavailableTask:
        def delay(self, job_id: str) -> None:
            raise RuntimeError(f"Celery is unavailable for job {job_id}")

    scrape_job_task = _UnavailableTask()
