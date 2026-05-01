import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from ph.domain.models import TaskStatus

TagName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]

class TaskCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    project_id: uuid.UUID | None = None
    due_at: datetime | None = None
    priority: int = Field(default=3, ge=1, le=5)
    tags: list[str] = Field(default_factory=list, max_length=50)


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    status: str
    priority: int
    due_at: datetime | None
    project_id: uuid.UUID | None
    tags: list[str]


class TaskPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # PATCH semantics: router uses model_dump(exclude_unset=True)
    # omitted field -> unchanged
    # explicit null -> handled in service as nullable/non-nullable validation

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None)
    status: TaskStatus | None = Field(default=None)
    priority: int | None = Field(default=None, ge=1, le=5)
    due_at: datetime | None = Field(default=None)
    project_id: uuid.UUID | None = Field(default=None)
    tags: list[TagName] | None = Field(default=None, max_length=50)


    @field_validator("tags")
    @classmethod
    def validate_tags(cls, v):
        if v is None:
            return v
        # запрет пустых/пробельных элементов
        cleaned = []
        for t in v:
            if t is None:
                raise ValueError("tag cannot be null")
            s = str(t).strip()
            if not s:
                raise ValueError("tag cannot be empty")
            cleaned.append(s)
        return cleaned
