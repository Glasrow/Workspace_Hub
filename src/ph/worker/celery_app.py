import os
from datetime import timedelta

from celery import Celery
from kombu import Exchange, Queue

celery = Celery(
    "ph",
    broker=os.getenv("CELERY_BROKER_URL"),
    backend=os.getenv("CELERY_RESULT_BACKEND"),
    include=["ph.worker.outbox_tasks"],
    )

celery.conf.update(
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=60,
    task_default_queue="celery",
    task_queues=(
        Queue("celery"),
        Queue(
            "ph.domain_events",
            Exchange("ph.events", type="topic", durable=True),
            routing_key="#",
            durable=True,
        ),
    ),
    beat_schedule={
        "publish-outbox-batch-every-2-seconds": {
            "task": "ph.publish_outbox_batch",
            "schedule": timedelta(seconds=2),
            "kwargs": {"batch_size": 100},
        }
    },
    )

@celery.task(name="ph.ping")
def ping() -> str:
    return "pong"
