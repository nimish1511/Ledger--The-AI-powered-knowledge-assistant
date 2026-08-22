"""
Celery app configuration.

Redis serves double duty as both broker and result backend, which is fine at
this scale and avoids running a third infra piece (RabbitMQ) for a portfolio
project. `beat_schedule` drives scheduled incremental syncs so ingestion
doesn't rely on the user remembering to click "sync".
"""
from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "knowledge_assistant",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,  # redelivers a task if the worker dies mid-execution
    worker_prefetch_multiplier=1,  # avoids one worker hoarding many long ingestion jobs
    task_default_retry_delay=60,
    task_time_limit=60 * 30,  # hard kill after 30 min — protects against a stuck provider call
    beat_schedule={
        "scheduled-incremental-sync": {
            "task": "app.workers.tasks.run_scheduled_sync_for_all_sources",
            "schedule": crontab(minute=0, hour="*/6"),  # every 6 hours
        },
    },
)
