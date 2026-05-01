import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ph.core.db import get_sessionmaker
from ph.core.exceptions import ConflictError
from ph.core.models import User
from ph.domain.services.tasks import TasksService
from tests.helpers import bootstrap_user, get_current_user_id


@pytest.mark.asyncio
async def test_tasks_service_create_integrity_error_maps_to_conflict_error(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, workspace_id, email = await bootstrap_user(client)
    user_id = uuid.UUID(await get_current_user_id(client, token))

    session_factory = get_sessionmaker()
    async with session_factory() as db:
        user = await db.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.id == user_id

        async def _commit_raises_integrity_error(*args: object, **kwargs: object) -> None:
            raise IntegrityError("synthetic commit conflict", params=None, orig=Exception("synthetic"))

        monkeypatch.setattr(db, "commit", _commit_raises_integrity_error)

        service = TasksService(db)
        with pytest.raises(ConflictError) as exc_info:
            await service.create(
                workspace_id=uuid.UUID(workspace_id),
                created_by=user_id,
                title=f"task-{uuid.uuid4().hex[:8]}",
                description=None,
                project_id=None,
                due_at=None,
                priority=3,
                tags=[],
            )

    exc = exc_info.value
    assert exc.code == "task_conflict"
    assert exc.message == "Task conflict"
