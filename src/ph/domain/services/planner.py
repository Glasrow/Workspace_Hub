import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Final

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.exceptions import ConflictError, NotFoundError
from ph.domain.models import PlannerEntry, PlannerKind
from ph.domain.services.outbox import enqueue_outbox_event
from ph.shared.time import ensure_utc, utc_now

_UNSET: Final = object()


def _day_bounds(day_value: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day_value, time.min).replace(tzinfo=UTC)
    end = start + timedelta(days=1)
    return start, end


def _week_bounds(week_start: date) -> tuple[datetime, datetime]:
    start = datetime.combine(week_start, time.min).replace(tzinfo=UTC)
    end = start + timedelta(days=7)
    return start, end


def _validate_by_kind(
    *,
    kind: PlannerKind,
    starts_at: datetime | None,
    ends_at: datetime | None,
    day_date: date | None,
    week_start_date: date | None,
) -> None:
    if kind == PlannerKind.event:
        if starts_at is None:
            raise HTTPException(status_code=422, detail="starts_at is required for kind=event")
        if ends_at is not None and ends_at < starts_at:
            raise HTTPException(status_code=422, detail="ends_at must be greater than or equal to starts_at")
        if day_date is not None or week_start_date is not None:
            raise HTTPException(status_code=422, detail="day_date/week_start_date must be null for kind=event")
        return

    if kind == PlannerKind.day_item:
        if day_date is None:
            raise HTTPException(status_code=422, detail="day_date is required for kind=day_item")
        if week_start_date is not None:
            raise HTTPException(status_code=422, detail="week_start_date must be null for kind=day_item")
        if starts_at is not None or ends_at is not None:
            raise HTTPException(status_code=422, detail="starts_at/ends_at must be null for kind=day_item")
        return

    if kind == PlannerKind.week_item:
        if week_start_date is None:
            raise HTTPException(status_code=422, detail="week_start_date is required for kind=week_item")
        if day_date is not None:
            raise HTTPException(status_code=422, detail="day_date must be null for kind=week_item")
        if starts_at is not None or ends_at is not None:
            raise HTTPException(status_code=422, detail="starts_at/ends_at must be null for kind=week_item")
        return


class PlannerService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(
        self,
        workspace_id: uuid.UUID,
        created_by: uuid.UUID,
        *,
        kind: PlannerKind,
        title: str,
        description: str | None,
        starts_at: datetime | None,
        ends_at: datetime | None,
        is_all_day: bool,
        day_date: date | None,
        week_start_date: date | None,
    ) -> PlannerEntry:
        starts_at = ensure_utc(starts_at)
        ends_at = ensure_utc(ends_at)
        _validate_by_kind(
            kind=kind,
            starts_at=starts_at,
            ends_at=ends_at,
            day_date=day_date,
            week_start_date=week_start_date,
        )

        entry = PlannerEntry(
            workspace_id=workspace_id,
            created_by=created_by,
            kind=kind,
            title=title.strip(),
            description=description,
            starts_at=starts_at,
            ends_at=ends_at,
            is_all_day=is_all_day,
            day_date=day_date,
            week_start_date=week_start_date,
            updated_at=utc_now(),
        )
        self.db.add(entry)
        await self.db.flush()
        entry_id = entry.id

        enqueue_outbox_event(
            self.db,
            workspace_id=workspace_id,
            aggregate="planner",
            event_type="planner.created",
            entity_id=entry_id,
            payload={
                "kind": kind.value,
                "starts_at": starts_at.isoformat() if starts_at is not None else None,
                "ends_at": ends_at.isoformat() if ends_at is not None else None,
                "is_all_day": is_all_day,
                "day_date": day_date.isoformat() if day_date is not None else None,
                "week_start_date": week_start_date.isoformat() if week_start_date is not None else None,
            },
        )

        try:
            await self.db.commit()
        except IntegrityError as err:
            await self.db.rollback()
            raise ConflictError(code="planner_conflict", message="Planner conflict") from err

        await self.db.refresh(entry)
        return entry

    async def list_entries(
        self,
        workspace_id: uuid.UUID,
        *,
        day: date | None,
        week_start: date | None,
        starts_from: datetime | None,
        starts_to: datetime | None,
        limit: int,
        offset: int,
    ) -> list[PlannerEntry]:
        mode_count = int(day is not None) + int(week_start is not None) + int(starts_from is not None or starts_to is not None)
        if mode_count > 1:
            raise HTTPException(status_code=422, detail="use only one list mode: day, week_start or starts_from/starts_to")

        stmt = select(PlannerEntry).where(PlannerEntry.workspace_id == workspace_id)

        if day is not None:
            day_start, day_end = _day_bounds(day)
            stmt = stmt.where(
                (PlannerEntry.day_date == day)
                | (PlannerEntry.starts_at.is_not(None) & (PlannerEntry.starts_at >= day_start) & (PlannerEntry.starts_at < day_end))
            )
        elif week_start is not None:
            week_dt_start, week_dt_end = _week_bounds(week_start)
            week_end_date = week_start + timedelta(days=7)
            stmt = stmt.where(
                (PlannerEntry.week_start_date == week_start)
                | (PlannerEntry.day_date.is_not(None) & (PlannerEntry.day_date >= week_start) & (PlannerEntry.day_date < week_end_date))
                | (PlannerEntry.starts_at.is_not(None) & (PlannerEntry.starts_at >= week_dt_start) & (PlannerEntry.starts_at < week_dt_end))
            )
        else:
            starts_from = ensure_utc(starts_from)
            starts_to = ensure_utc(starts_to)
            if starts_from is not None:
                stmt = stmt.where(PlannerEntry.starts_at >= starts_from)
            if starts_to is not None:
                stmt = stmt.where(PlannerEntry.starts_at <= starts_to)

        stmt = stmt.order_by(
            PlannerEntry.starts_at.asc().nulls_last(),
            PlannerEntry.day_date.asc().nulls_last(),
            PlannerEntry.week_start_date.asc().nulls_last(),
            PlannerEntry.created_at.desc(),
            PlannerEntry.id.asc(),
        ).limit(limit).offset(offset)

        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get(self, workspace_id: uuid.UUID, entry_id: uuid.UUID) -> PlannerEntry:
        entry = await self.db.scalar(
            select(PlannerEntry).where(
                and_(PlannerEntry.workspace_id == workspace_id, PlannerEntry.id == entry_id)
            )
        )
        if not entry:
            raise NotFoundError(code="planner_entry_not_found", message="Planner entry not found")
        return entry

    async def patch(
        self,
        workspace_id: uuid.UUID,
        entry_id: uuid.UUID,
        *,
        kind: PlannerKind | None | object = _UNSET,
        title: str | None | object = _UNSET,
        description: str | None | object = _UNSET,
        starts_at: datetime | None | object = _UNSET,
        ends_at: datetime | None | object = _UNSET,
        is_all_day: bool | None | object = _UNSET,
        day_date: date | None | object = _UNSET,
        week_start_date: date | None | object = _UNSET,
    ) -> PlannerEntry:
        entry = await self.db.scalar(
            select(PlannerEntry).where(
                and_(PlannerEntry.workspace_id == workspace_id, PlannerEntry.id == entry_id)
            )
        )
        if not entry:
            raise NotFoundError(code="planner_entry_not_found", message="Planner entry not found")

        touched = False
        changes: dict[str, object] = {}

        if kind is not _UNSET:
            if kind is None:
                raise HTTPException(status_code=422, detail="kind cannot be null")
            entry.kind = kind
            changes["kind"] = kind.value
            touched = True

        if title is not _UNSET:
            if title is None:
                raise HTTPException(status_code=422, detail="title cannot be null")
            title_value = title.strip()
            entry.title = title_value
            changes["title"] = title_value
            touched = True

        if description is not _UNSET:
            entry.description = description
            changes["description"] = description
            touched = True

        if starts_at is not _UNSET:
            starts_at_value = ensure_utc(starts_at)
            entry.starts_at = starts_at_value
            changes["starts_at"] = starts_at_value.isoformat() if starts_at_value is not None else None
            touched = True

        if ends_at is not _UNSET:
            ends_at_value = ensure_utc(ends_at)
            entry.ends_at = ends_at_value
            changes["ends_at"] = ends_at_value.isoformat() if ends_at_value is not None else None
            touched = True

        if is_all_day is not _UNSET:
            if is_all_day is None:
                raise HTTPException(status_code=422, detail="is_all_day cannot be null")
            entry.is_all_day = is_all_day
            changes["is_all_day"] = is_all_day
            touched = True

        if day_date is not _UNSET:
            entry.day_date = day_date
            changes["day_date"] = day_date.isoformat() if day_date is not None else None
            touched = True

        if week_start_date is not _UNSET:
            entry.week_start_date = week_start_date
            changes["week_start_date"] = week_start_date.isoformat() if week_start_date is not None else None
            touched = True

        _validate_by_kind(
            kind=entry.kind,
            starts_at=entry.starts_at,
            ends_at=entry.ends_at,
            day_date=entry.day_date,
            week_start_date=entry.week_start_date,
        )

        if touched:
            entry.updated_at = utc_now()
            enqueue_outbox_event(
                self.db,
                workspace_id=workspace_id,
                aggregate="planner",
                event_type="planner.updated",
                entity_id=entry_id,
                payload={"changes": changes},
            )

        try:
            await self.db.commit()
        except IntegrityError as err:
            await self.db.rollback()
            raise ConflictError(code="planner_conflict", message="Planner conflict") from err

        await self.db.refresh(entry)
        return entry

    async def delete(self, workspace_id: uuid.UUID, entry_id: uuid.UUID) -> None:
        entry = await self.db.scalar(
            select(PlannerEntry).where(
                and_(PlannerEntry.workspace_id == workspace_id, PlannerEntry.id == entry_id)
            )
        )
        if not entry:
            raise NotFoundError(code="planner_entry_not_found", message="Planner entry not found")

        await self.db.delete(entry)
        await self.db.commit()
