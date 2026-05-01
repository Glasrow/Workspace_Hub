import asyncio
import logging
import uuid
from collections import Counter
from time import perf_counter

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from ph.core.config import settings
from ph.core.models import OutboxEvent, ProcessedEvent
from ph.shared.time import utc_now
from ph.worker.celery_app import celery

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 10
DEFAULT_BATCH_SIZE = 100

_LOOP: asyncio.AbstractEventLoop | None = None
_ENGINE: AsyncEngine | None = None
_SESSIONMAKER: async_sessionmaker[AsyncSession] | None = None


def _get_loop() -> asyncio.AbstractEventLoop:
    global _LOOP
    if _LOOP is None or _LOOP.is_closed():
        _LOOP = asyncio.new_event_loop()
        asyncio.set_event_loop(_LOOP)
    return _LOOP


def _get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    global _ENGINE, _SESSIONMAKER
    if _SESSIONMAKER is None:
        _ENGINE = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            poolclass=NullPool,
        )
        _SESSIONMAKER = async_sessionmaker(
            bind=_ENGINE,
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _SESSIONMAKER


def _run_in_worker_loop(coro):
    loop = _get_loop()
    return loop.run_until_complete(coro)


async def _publish_outbox_batch_async(batch_size: int) -> dict:
    started_at = perf_counter()
    logger.info(
        "outbox publisher tick",
        extra={"batch_size": batch_size},
    )

    selected = 0
    published = 0
    failed = 0
    selected_types: Counter[str] = Counter()
    session_factory = _get_sessionmaker()

    while selected < batch_size:
        async with session_factory() as db:
            stmt = (
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None), OutboxEvent.attempts < MAX_ATTEMPTS)
                .order_by(OutboxEvent.created_at.asc(), OutboxEvent.id.asc())
                .limit(1)
                .with_for_update(of=OutboxEvent, skip_locked=True)
            )
            row = await db.scalar(stmt)
            if row is None:
                break

            selected += 1
            selected_types.update([row.event_type])
            publish_failed = False

            try:
                celery.send_task(
                    "ph.handle_domain_event",
                    kwargs={
                        "event_id": str(row.event_id),
                        "event_type": row.event_type,
                        "payload": row.payload,
                        "workspace_id": str(row.workspace_id),
                    },
                    exchange="ph.events",
                    exchange_type="topic",
                    routing_key=row.event_type,
                    serializer="json",
                )
                row.published_at = utc_now()
                row.last_error = None
            except Exception as exc:
                publish_failed = True
                row.attempts = row.attempts + 1
                row.last_error = str(exc)
                logger.exception(
                    "outbox publish failed",
                    extra={
                        "event_id": str(row.event_id),
                        "event_type": row.event_type,
                        "attempts": row.attempts,
                    },
                )
                if row.attempts >= MAX_ATTEMPTS:
                    logger.warning(
                        "outbox publish max attempts reached",
                        extra={
                            "event_id": str(row.event_id),
                            "event_type": row.event_type,
                            "attempts": row.attempts,
                            "max_attempts": MAX_ATTEMPTS,
                        },
                    )

            try:
                await db.commit()
            except Exception:
                await db.rollback()
                failed += 1
                logger.exception(
                    "outbox row state commit failed",
                    extra={"event_id": str(row.event_id), "event_type": row.event_type},
                )
                continue

            if publish_failed:
                failed += 1
            else:
                published += 1

    summary = {
        "batch_size": batch_size,
        "max_attempts": MAX_ATTEMPTS,
        "selected": selected,
        "published": published,
        "failed": failed,
        "selected_types": dict(selected_types),
        "duration_ms": int((perf_counter() - started_at) * 1000),
    }
    logger.info("outbox publisher summary", extra=summary)
    return summary


@celery.task(name="ph.publish_outbox_batch")
def publish_outbox_batch(batch_size: int = DEFAULT_BATCH_SIZE) -> dict:
    try:
        return _run_in_worker_loop(_publish_outbox_batch_async(batch_size=batch_size))
    except Exception:
        logger.exception("outbox publisher task crashed", extra={"batch_size": batch_size})
        return {"selected": 0, "published": 0, "failed": 1, "selected_types": {}, "error": "publisher crashed"}


async def _handle_domain_event_async(
    *,
    event_id: str,
    event_type: str,
    payload: dict,
    workspace_id: str,
    consumer: str,
) -> dict:
    event_uuid = uuid.UUID(event_id)
    session_factory = _get_sessionmaker()

    async with session_factory() as db:
        stmt = (
            insert(ProcessedEvent)
            .values(event_id=event_uuid, processed_at=utc_now(), consumer=consumer)
            .on_conflict_do_nothing(index_elements=["event_id", "consumer"])
        )
        result = await db.execute(stmt)
        await db.commit()

    if result.rowcount == 0:
        logger.info(
            "domain event processed",
            extra={
                "event_id": event_id,
                "event_type": event_type,
                "workspace_id": workspace_id,
                "consumer": consumer,
                "status": "already_processed",
            },
        )
        return {"ok": True, "status": "already_processed"}

    logger.info(
        "domain event processed",
        extra={
            "event_id": event_id,
            "event_type": event_type,
            "workspace_id": workspace_id,
            "consumer": consumer,
            "status": "processed",
            "payload": payload,
        },
    )
    return {"ok": True, "status": "processed"}


@celery.task(name="ph.handle_domain_event")
def handle_domain_event(
    event_id: str,
    event_type: str,
    payload: dict,
    workspace_id: str,
    consumer: str = "analytics",
) -> dict:
    try:
        return _run_in_worker_loop(
            _handle_domain_event_async(
                event_id=event_id,
                event_type=event_type,
                payload=payload,
                workspace_id=workspace_id,
                consumer=consumer,
            )
        )
    except Exception:
        logger.exception(
            "domain event handler task crashed",
            extra={
                "event_id": event_id,
                "event_type": event_type,
                "workspace_id": workspace_id,
                "consumer": consumer,
            },
        )
        return {"ok": False, "status": "error"}
