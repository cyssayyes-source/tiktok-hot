"""Optional Celery application for production scrape workers."""

from __future__ import annotations

import os

try:
    from celery import Celery
except ImportError:  # Local development can use the persistent thread fallback.
    celery_app = None
else:
    celery_app = Celery(
        "tiktok_pulse",
        broker=os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0"),
        backend=os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1"),
    )
    celery_app.conf.update(
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_time_limit=660,
        task_soft_time_limit=600,
        worker_prefetch_multiplier=1,
    )
