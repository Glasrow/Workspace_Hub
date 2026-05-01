import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Final

from fastapi import HTTPException
from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ph.core.exceptions import ConflictError, NotFoundError
from ph.domain.models import Project, Tag, Task, TaskStatus, TaskTag
from ph.domain.normalizers import normalize_tag
from ph.domain.services.outbox import enqueue_outbox_event
from ph.shared.time import ensure_utc, utc_now

_UNSET: Final = object()


def normalize_title(title: str) -> str:
    t = (title or "").strip()
    return " ".join(t.split())


class TasksService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _ensure_project_belongs_to_workspace(self, workspace_id: uuid.UUID, project_id: uuid.UUID) -> None:
        ok = await self.db.scalar(
            select(exists().where(Project.id == project_id, Project.workspace_id == workspace_id))
        )
        if not ok:
            raise NotFoundError(code="project_not_found", message="Project not found")

    async def _get_or_create_tags(self, workspace_id: uuid.UUID, names: Sequence[str]) -> list[Tag]:
        normalized_names = []
        for raw_name in (names or []):
            normalized = normalize_tag(raw_name)
            if normalized:
                normalized_names.append(normalized)

        norm = sorted(set(normalized_names))
        if not norm:
            return []

        # ✅ Postgres upsert: не rollback-ит внешний txn
        values = [{"workspace_id": workspace_id, "name": n} for n in norm]
        stmt = insert(Tag).values(values).on_conflict_do_nothing(
            index_elements=["workspace_id", "name"]
        )
        await self.db.execute(stmt)

        res = await self.db.execute(
            select(Tag).where(Tag.workspace_id == workspace_id, Tag.name.in_(norm))
        )
        existing = {t.name: t for t in res.scalars().all()}
        return [existing[n] for n in norm if n in existing]

    async def create(
        self,
        workspace_id: uuid.UUID,
        created_by: uuid.UUID,
        *,
        title: str,
        description: str | None,
        project_id: uuid.UUID | None,
        due_at: datetime | None,
        priority: int,
        tags: list[str],
    ) -> Task:
        if project_id is not None:
            await self._ensure_project_belongs_to_workspace(workspace_id, project_id)

        t = Task(
            workspace_id=workspace_id,
            created_by=created_by,
            title=normalize_title(title),
            description=description,
            project_id=project_id,
            due_at=ensure_utc(due_at),
            priority=priority,
            status=TaskStatus.todo,
            updated_at=utc_now(),
        )
        self.db.add(t)

        try:
            await self.db.flush()
            task_id = t.id

            tag_objs = await self._get_or_create_tags(workspace_id, tags)
            for tag in tag_objs:
                self.db.add(TaskTag(task_id=t.id, tag_id=tag.id))

            enqueue_outbox_event(
                self.db,
                workspace_id=workspace_id,
                aggregate="task",
                event_type="task.created",
                entity_id=task_id,
                payload={
                    "status": t.status.value,
                    "project_id": str(project_id) if project_id is not None else None,
                    "due_at": t.due_at.isoformat() if t.due_at is not None else None,
                    "tags": [tag.name for tag in tag_objs],
                },
            )

            await self.db.commit()
        except IntegrityError as err:
            await self.db.rollback()
            raise ConflictError(code="task_conflict", message="Task conflict") from err

        self.db.expire_all()
        task = await self.db.scalar(
            select(Task)
            .where(Task.id == task_id, Task.workspace_id == workspace_id)
            .options(selectinload(Task.tags))
        )
        assert task is not None
        return task

    async def list_tasks(
        self,
        workspace_id: uuid.UUID,
        *,
        status: TaskStatus | None = None,
        project_id: uuid.UUID | None = None,
        due_from: datetime | None = None,
        due_to: datetime | None = None,
        tag: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Task]:
        due_from = ensure_utc(due_from)
        due_to = ensure_utc(due_to)
        if due_from is not None and due_to is not None and due_from > due_to:
            raise HTTPException(status_code=422, detail="due_from must be less than or equal to due_to")

        stmt = (
            select(Task)
            .where(Task.workspace_id == workspace_id)
            .options(selectinload(Task.tags))
            .order_by(Task.due_at.asc().nulls_last(), Task.created_at.desc(), Task.id.asc())
            .limit(limit)
            .offset(offset)
        )

        if status is not None:
            stmt = stmt.where(Task.status == status)
        if project_id is not None:
            stmt = stmt.where(Task.project_id == project_id)
        if due_from is not None:
            stmt = stmt.where(Task.due_at >= due_from)
        if due_to is not None:
            stmt = stmt.where(Task.due_at <= due_to)

        if tag:
            tname = normalize_tag(tag)
            tag_exists = (
                select(1)
                .select_from(TaskTag)
                .join(Tag, Tag.id == TaskTag.tag_id)
                .where(
                    TaskTag.task_id == Task.id,
                    Tag.workspace_id == workspace_id,
                    func.lower(Tag.name) == tname,
                )
                .exists()
            )
            stmt = stmt.where(tag_exists)

        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def patch(
        self,
        workspace_id: uuid.UUID,
        task_id: uuid.UUID,
        *,
        title: str | None | object = _UNSET,
        description: str | None | object = _UNSET,
        status: TaskStatus | None | object = _UNSET,
        priority: int | None | object = _UNSET,
        due_at: datetime | None | object = _UNSET,
        project_id: uuid.UUID | None | object = _UNSET,
        tags: list[str] | None | object = _UNSET,  # UNSET=keep, []=clear, None=422
    ) -> Task:
        task = await self.db.scalar(
            select(Task)
            .where(Task.workspace_id == workspace_id, Task.id == task_id)
            .options(selectinload(Task.tags))
        )
        if not task:
            raise NotFoundError(code="task_not_found", message="Task not found")

        task_id = task.id  # keep PK for outbox event payload

        touched = False
        changes: dict[str, object] = {}

        if title is not _UNSET:
            if title is None:
                raise HTTPException(status_code=422, detail="title cannot be null")
            new_title = normalize_title(title)
            task.title = new_title
            changes["title"] = new_title
            touched = True

        if description is not _UNSET:
            task.description = description
            changes["description"] = description
            touched = True

        if status is not _UNSET:
            if status is None:
                raise HTTPException(status_code=422, detail="status cannot be null")
            task.status = status
            changes["status"] = status.value
            touched = True

        if priority is not _UNSET:
            if priority is None:
                raise HTTPException(status_code=422, detail="priority cannot be null")
            task.priority = priority
            changes["priority"] = priority
            touched = True

        if due_at is not _UNSET:
            due_at_value = ensure_utc(due_at)
            task.due_at = due_at_value
            changes["due_at"] = due_at_value.isoformat() if due_at_value is not None else None
            touched = True

        if project_id is not _UNSET:
            if project_id is not None:
                await self._ensure_project_belongs_to_workspace(workspace_id, project_id)
            task.project_id = project_id
            changes["project_id"] = str(project_id) if project_id is not None else None
            touched = True

        if tags is not _UNSET:
            if tags is None:
                raise HTTPException(status_code=422, detail="tags cannot be null")

            new_tags = await self._get_or_create_tags(workspace_id, tags)
            new_ids = {t.id for t in new_tags}
            old_ids = {t.id for t in task.tags}

            to_add = new_ids - old_ids
            to_del = old_ids - new_ids

            if to_del:
                await self.db.execute(
                    delete(TaskTag).where(
                        TaskTag.task_id == task.id,
                        TaskTag.tag_id.in_(to_del),
                    )
                )
            for tid in to_add:
                self.db.add(TaskTag(task_id=task.id, tag_id=tid))

            if to_add or to_del:
                changes["tags"] = [t.name for t in new_tags]
                touched = True

        if touched:
            task.updated_at = utc_now()
            enqueue_outbox_event(
                self.db,
                workspace_id=workspace_id,
                aggregate="task",
                event_type="task.updated",
                entity_id=task_id,
                payload={"changes": changes},
            )

        try:
            await self.db.commit()
        except IntegrityError as err:
            await self.db.rollback()
            raise ConflictError(code="task_conflict", message="Task conflict") from err

        # не отдаём stale relationship (expire_on_commit=False)
        self.db.expire_all()

        task2 = await self.db.scalar(
            select(Task)
            .where(Task.workspace_id == workspace_id, Task.id == task_id)
            .options(selectinload(Task.tags))
        )
        assert task2 is not None
        return task2

