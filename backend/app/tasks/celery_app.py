"""Celery + Redis configuration and periodic Beat schedule."""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "ai_job_application_agent",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.tasks.scheduled_jobs"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "scheduled-job-discovery-every-6-hours": {
            "task": "app.tasks.scheduled_jobs.run_scheduled_job_discovery",
            "schedule": crontab(minute=0, hour=f"*/{max(1, settings.job_search_interval_hours)}"),
        },
    },
)
