import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ph.domain.models import PlannerKind


class PlannerCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: PlannerKind
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None

    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_all_day: bool = False

    day_date: date | None = None
    week_start_date: date | None = None

    @model_validator(mode="after")
    def validate_by_kind(self) -> "PlannerCreateIn":
        if self.kind == PlannerKind.event:
            if self.starts_at is None:
                raise ValueError("starts_at is required for kind=event")
            if self.ends_at is not None and self.ends_at < self.starts_at:
                raise ValueError("ends_at must be greater than or equal to starts_at")
            return self

        if self.kind == PlannerKind.day_item:
            if self.day_date is None:
                raise ValueError("day_date is required for kind=day_item")
            if self.starts_at is not None or self.ends_at is not None:
                raise ValueError("starts_at/ends_at must be null for kind=day_item")
            return self

        if self.kind == PlannerKind.week_item:
            if self.week_start_date is None:
                raise ValueError("week_start_date is required for kind=week_item")
            if self.starts_at is not None or self.ends_at is not None:
                raise ValueError("starts_at/ends_at must be null for kind=week_item")
            return self

        return self


class PlannerPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: PlannerKind | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None

    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_all_day: bool | None = None

    day_date: date | None = None
    week_start_date: date | None = None


class PlannerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: PlannerKind
    title: str
    description: str | None

    starts_at: datetime | None
    ends_at: datetime | None
    is_all_day: bool
    day_date: date | None
    week_start_date: date | None

    created_at: datetime
    updated_at: datetime
