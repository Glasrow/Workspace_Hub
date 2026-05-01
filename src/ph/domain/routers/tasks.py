import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ph.api.docs import (
    HTTP_401_UNAUTHORIZED_EXAMPLE,
    PROJECT_NOT_FOUND_EXAMPLE,
    TASK_CONFLICT_EXAMPLE,
    TASK_NOT_FOUND_EXAMPLE,
    VALIDATION_ERROR_EXAMPLE,
    error_response_doc,
)
from ph.core.db import get_db
from ph.domain.schemas.tasks import TaskCreateIn, TaskOut, TaskPatchIn
from ph.domain.services.tasks import TasksService
from ph.iam.deps import get_current_user, get_current_workspace

router = APIRouter(prefix="/tasks", tags=["tasks"])


def to_out(t) -> TaskOut:
    return TaskOut(
        id=t.id,
        title=t.title,
        description=t.description,
        status=t.status.value if hasattr(t.status, "value") else str(t.status),
        priority=t.priority,
        due_at=t.due_at,
        project_id=t.project_id,
        tags=[tag.name for tag in getattr(t, "tags", [])],
    )


@router.post(
    "",
    response_model=TaskOut,
    summary="Create Task",
    description="Create a task in the current workspace.",
    responses={
        401: error_response_doc("Unauthorized.", HTTP_401_UNAUTHORIZED_EXAMPLE),
        404: error_response_doc(
            "Project not found in current workspace.",
            PROJECT_NOT_FOUND_EXAMPLE,
        ),
        409: error_response_doc("Conflict while creating task.", TASK_CONFLICT_EXAMPLE),
        422: error_response_doc("Validation error.", VALIDATION_ERROR_EXAMPLE),
    },
)
async def create_task(
    payload: TaskCreateIn,
    ws_role=Depends(get_current_workspace),
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    ws, _role = ws_role
    task = await TasksService(db).create(
        ws.id,
        user.id,
        title=payload.title,
        description=payload.description,
        project_id=payload.project_id,
        due_at=payload.due_at,
        priority=payload.priority,
        tags=payload.tags,
    )
    return to_out(task)


@router.get(
    "",
    response_model=list[TaskOut],
    summary="List Tasks",
    description="List workspace tasks with optional status/project/date/tag filters and pagination.",
)
async def list_tasks(
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
    status: str | None = Query(
        default=None,
        description="todo|in_progress|done|canceled",
        examples=["todo", "in_progress"],
    ),
    project_id: uuid.UUID | None = Query(default=None),
    due_from: datetime | None = Query(
        default=None,
        description="Lower bound for due_at (inclusive), ISO-8601 datetime.",
        examples=["2026-02-01T00:00:00Z"],
    ),
    due_to: datetime | None = Query(
        default=None,
        description="Upper bound for due_at (inclusive), ISO-8601 datetime.",
        examples=["2026-02-28T23:59:59Z"],
    ),
    tag: str | None = Query(
        default=None,
        description="Filter tasks that have this tag.",
        examples=["work", "urgent"],
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[TaskOut]:
    ws, _role = ws_role
    svc = TasksService(db)

    parsed_status = None
    if status is not None:
        try:
            from ph.domain.models import TaskStatus
            parsed_status = TaskStatus(status)
        except ValueError as err:
            raise HTTPException(status_code=422, detail="invalid status") from err

    items = await svc.list_tasks(
        ws.id,
        status=parsed_status,
        project_id=project_id,
        due_from=due_from,
        due_to=due_to,
        tag=tag,
        limit=limit,
        offset=offset,
    )
    return [to_out(x) for x in items]


@router.patch(
    "/{task_id}",
    response_model=TaskOut,
    summary="Patch Task",
    description="Partially update task fields. Omitted fields are preserved.",
    responses={
        401: error_response_doc("Unauthorized.", HTTP_401_UNAUTHORIZED_EXAMPLE),
        404: error_response_doc(
            "Task not found in current workspace.",
            TASK_NOT_FOUND_EXAMPLE,
        ),
        409: error_response_doc("Conflict while updating task.", TASK_CONFLICT_EXAMPLE),
        422: error_response_doc("Validation error.", VALIDATION_ERROR_EXAMPLE),
    },
)
async def patch_task(
    task_id: uuid.UUID,
    payload: TaskPatchIn,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    ws, _role = ws_role

    # preserve PATCH semantics
    data = payload.model_dump(exclude_unset=True, exclude_none=False)

    task = await TasksService(db).patch(
        ws.id,
        task_id,
        **data,
    )
    return to_out(task)
