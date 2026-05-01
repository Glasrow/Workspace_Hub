import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.models import OutboxEvent


def _jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    if isinstance(value, tuple):
        return [_jsonable(v) for v in value]
    return value


def enqueue_outbox_event(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    aggregate: str,
    event_type: str,
    entity_id: uuid.UUID,
    payload: dict[str, Any],
) -> str:
    event_id_str = str(uuid.uuid4())
    outbox_row = OutboxEvent(
        event_id=uuid.UUID(event_id_str),
        workspace_id=workspace_id,
        aggregate=aggregate,
        event_type=event_type,
        payload=_jsonable(
            {
                "workspace_id": workspace_id,
                "entity_id": entity_id,
                **(payload or {}),
            }
        ),
    )
    session.add(outbox_row)
    return event_id_str
