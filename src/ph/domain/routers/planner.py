import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.db import get_db
from ph.domain.schemas.planner import PlannerCreateIn, PlannerOut, PlannerPatchIn
from ph.domain.services.planner import PlannerService
from ph.iam.deps import get_current_user, get_current_workspace

router = APIRouter(prefix="/planner", tags=["planner"])


def to_out(entry) -> PlannerOut:
    return PlannerOut(
        id=entry.id,
        kind=entry.kind,
        title=entry.title,
        description=entry.description,
        starts_at=entry.starts_at,
        ends_at=entry.ends_at,
        is_all_day=entry.is_all_day,
        day_date=entry.day_date,
        week_start_date=entry.week_start_date,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


@router.post(
    "",
    response_model=PlannerOut,
    summary="Create Planner Entry",
    description="Create an event/day_item/week_item entry in the current workspace.",
)
async def create_entry(
    payload: PlannerCreateIn,
    ws_role=Depends(get_current_workspace),
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlannerOut:
    ws, _ = ws_role
    entry = await PlannerService(db).create(
        ws.id,
        user.id,
        kind=payload.kind,
        title=payload.title,
        description=payload.description,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        is_all_day=payload.is_all_day,
        day_date=payload.day_date,
        week_start_date=payload.week_start_date,
    )
    return to_out(entry)


@router.get(
    "",
    response_model=list[PlannerOut],
    summary="List Planner Entries",
    description="List planner entries in one mode: day view, week view, or starts_at range; includes pagination.",
)
async def list_entries(
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
    day: date | None = Query(
        default=None,
        description="Day mode (YYYY-MM-DD).",
        examples=["2026-02-15"],
    ),
    week_start: date | None = Query(
        default=None,
        description="Week mode start date (YYYY-MM-DD).",
        examples=["2026-02-09"],
    ),
    starts_from: datetime | None = Query(
        default=None,
        description="Range mode start datetime (ISO-8601, inclusive).",
        examples=["2026-02-15T00:00:00Z"],
    ),
    starts_to: datetime | None = Query(
        default=None,
        description="Range mode end datetime (ISO-8601, inclusive).",
        examples=["2026-02-21T23:59:59Z"],
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[PlannerOut]:
    ws, _ = ws_role
    items = await PlannerService(db).list_entries(
        ws.id,
        day=day,
        week_start=week_start,
        starts_from=starts_from,
        starts_to=starts_to,
        limit=limit,
        offset=offset,
    )
    return [to_out(x) for x in items]


@router.get(
    "/{entry_id}",
    response_model=PlannerOut,
    summary="Get Planner Entry",
    description="Get planner entry by id inside current workspace.",
)
async def get_entry(
    entry_id: uuid.UUID,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> PlannerOut:
    ws, _ = ws_role
    entry = await PlannerService(db).get(ws.id, entry_id)
    return to_out(entry)


@router.patch(
    "/{entry_id}",
    response_model=PlannerOut,
    summary="Patch Planner Entry",
    description="Partially update planner entry; omitted fields are preserved.",
)
async def patch_entry(
    entry_id: uuid.UUID,
    payload: PlannerPatchIn,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> PlannerOut:
    ws, _ = ws_role
    data = payload.model_dump(exclude_unset=True)
    entry = await PlannerService(db).patch(ws.id, entry_id, **data)
    return to_out(entry)


@router.delete(
    "/{entry_id}",
    summary="Delete Planner Entry",
    description="Delete planner entry by id in current workspace.",
)
async def delete_entry(
    entry_id: uuid.UUID,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ws, _ = ws_role
    await PlannerService(db).delete(ws.id, entry_id)
    return {"ok": True}
