import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class NoteLinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=2000)
    title: str | None = Field(default=None, max_length=300)


class NoteCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list, max_length=50)
    links: list[NoteLinkIn] = Field(default_factory=list, max_length=50)


class NotePatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, max_length=200)
    body: str | None = None
    tags: list[str] | None = None  # None/omitted=не трогаем, []=очистить
    links: list[NoteLinkIn] | None = None  # replace-set (MVP)


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str | None
    body: str
    created_at: datetime
    updated_at: datetime
    tags: list[str]
    links: list[dict]
