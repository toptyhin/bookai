"""Celery application (Redis broker)."""
from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "diary_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.diary_tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_default_retry_delay=60,
    task_max_retries=3,
    task_default_queue="diary",
    task_routes={
        "diary.tasks.plan_diary": {"queue": "diary"},
        "diary.tasks.generate_entry": {"queue": "diary"},
        "diary.tasks.create_single_entry": {"queue": "diary"},
        "diary.tasks.daily_entry_cron": {"queue": "diary"},
        "diary.tasks.post_diary_to_instagram": {"queue": "diary"},
    },
    beat_schedule={
        "create-daily-entry-morning": {
            "task": "diary.tasks.daily_entry_cron",
            "schedule": crontab(hour=8, minute=0),  # Every day at 8:00 AM
        },
        "create-daily-entry-afternoon": {
            "task": "diary.tasks.daily_entry_cron",
            "schedule": crontab(hour=14, minute=0),  # Every day at 2:00 PM
        },
        "create-daily-entry-evening": {
            "task": "diary.tasks.daily_entry_cron",
            "schedule": crontab(hour=20, minute=0),  # Every day at 8:00 PM
        },
    },
)
