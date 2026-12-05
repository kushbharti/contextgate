"""Celery application. Background jobs run in a separate worker process."""

from celery import Celery
from celery.signals import setup_logging

from contextgate.core.config import get_settings
from contextgate.core.logging import configure_logging

settings = get_settings()

celery_app = Celery(
    "contextgate",
    broker=settings.redis_url,
    include=["contextgate.worker.tasks"],
)

celery_app.conf.update(
    # JSON only: messages are plain data and can never carry executable objects.
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    # Remove a message from Redis only after the task finished, so a crash means a retry.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Time limits work with the normal Linux pool. The Windows "solo" pool ignores them.
    task_time_limit=600,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600, "socket_connect_timeout": 2},
    # If Redis is down, fail fast, so an upload does not hang.
    task_publish_retry_policy={
        "max_retries": 1,
        "interval_start": 0,
        "interval_step": 0.2,
        "interval_max": 0.5,
    },
    timezone="UTC",
    enable_utc=True,
)


@setup_logging.connect
def configure_worker_logging(**kwargs: object) -> None:
    """Use the same JSON logging as the API instead of Celery's own format."""
    configure_logging(settings.log_level)