import uuid
from collections.abc import Sequence
from typing import Any, Final

from fastapi import HTTPException
from sqlalchemy import delete, exists, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ph.core.exceptions import ConflictError, NotFoundError
from ph.domain.models import Note, NoteLink, NoteTag, Tag
from ph.domain.normalizers import normalize_tag
from ph.domain.services.outbox import enqueue_outbox_event
from ph.shared.time import utc_now

_UNSET: Final = object()


class NotesService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _get_or_create_tags(self, workspace_id: uuid.UUID, names: Sequence[str]) -> list[Tag]:
        normalized_names = []
        for raw_name in (names or []):
            normalized = normalize_tag(raw_name)
            if normalized:
                normalized_names.append(normalized)

        norm = sorted(set(normalized_names))
        if not norm:
            return []
        stmt = insert(Tag).values([{"workspace_id": workspace_id, "name": n} for n in norm]).on_conflict_do_nothing(
            index_elements=["workspace_id", "name"]
        )
        await self.db.execute(stmt)
        res = await self.db.execute(select(Tag).where(Tag.workspace_id == workspace_id, Tag.name.in_(norm)))
        m = {t.name: t for t in res.scalars().all()}
        return [m[n] for n in norm if n in m]

    async def create(
        self,
        workspace_id: uuid.UUID,
        created_by: uuid.UUID,
        *,
        title: str | None,
        body: str,
        tags: list[str],
        links: list[dict],
    ) -> Note:
        n = Note(
            workspace_id=workspace_id,
            created_by=created_by,
            title=title,
            body=body,
            updated_at=utc_now(),
        )
        self.db.add(n)
        await self.db.flush()
        note_id = n.id

        tag_objs = await self._get_or_create_tags(workspace_id, tags)
        for tag in tag_objs:
            self.db.add(NoteTag(note_id=note_id, tag_id=tag.id))

        for link in links or []:
            self.db.add(NoteLink(note_id=note_id, url=link["url"], title=link.get("title")))

        try:
            enqueue_outbox_event(
                self.db,
                workspace_id=workspace_id,
                aggregate="note",
                event_type="note.created",
                entity_id=note_id,
                payload={
                    "title": title,
                    "tags": [tag.name for tag in tag_objs],
                },
            )
            await self.db.commit()

        except IntegrityError as err:
            await self.db.rollback()
            raise ConflictError(code="note_conflict", message="Note conflict") from err

        self.db.expire_all()
        note = await self.db.scalar(
            select(Note)
            .where(Note.id == note_id, Note.workspace_id == workspace_id)
            .options(selectinload(Note.tags), selectinload(Note.links))
        )
        assert note is not None
        return note

    async def get(self, workspace_id: uuid.UUID, note_id: uuid.UUID) -> Note:
        note = await self.db.scalar(
            select(Note)
            .where(Note.workspace_id == workspace_id, Note.id == note_id)
            .options(selectinload(Note.tags), selectinload(Note.links))
        )
        if not note:
            raise NotFoundError(code="note_not_found", message="Note not found")
        return note

    async def list_notes(
        self, workspace_id: uuid.UUID, *, tag: str | None, q: str | None, limit: int, offset: int
    ) -> list[Note]:
        stmt = (
            select(Note)
            .where(Note.workspace_id == workspace_id)
            .options(selectinload(Note.tags), selectinload(Note.links))
            .order_by(Note.created_at.desc(), Note.id.asc())
            .limit(limit)
            .offset(offset)
        )

        if tag:
            tname = normalize_tag(tag)
            stmt = stmt.where(
                exists()
                .where(NoteTag.note_id == Note.id)
                .where(NoteTag.tag_id == Tag.id)
                .where(Tag.workspace_id == workspace_id, Tag.name == tname)
            )

        if q:
            qq = f"%{q.strip()}%"
            stmt = stmt.where(or_(Note.title.ilike(qq), Note.body.ilike(qq)))

        res = await self.db.execute(stmt)
        return list(res.scalars().unique().all())

    async def patch(
        self,
        workspace_id: uuid.UUID,
        note_id: uuid.UUID,
        *,
        title: str | None | object = _UNSET,
        body: str | None | object = _UNSET,
        tags: list[str] | None | object = _UNSET,
        links: list[dict] | None | object = _UNSET,
    ) -> Note:
        note = await self.db.scalar(
            select(Note)
            .where(Note.workspace_id == workspace_id, Note.id == note_id)
            .options(selectinload(Note.tags), selectinload(Note.links))
        )
        if not note:
            raise NotFoundError(code="note_not_found", message="Note not found")

        note_pk = note.id  # keep PK for outbox payload / avoid touching ORM later

        touched = False
        changes: dict[str, Any] = {}

        if title is not _UNSET:
            note.title = title
            changes["title"] = title
            touched = True

        if body is not _UNSET:
            if body is None:
                raise HTTPException(status_code=422, detail="body cannot be null")
            note.body = body
            changes["body"] = body
            touched = True

        if tags is not _UNSET and tags is not None:
            new_tags = await self._get_or_create_tags(workspace_id, tags)
            new_ids = {t.id for t in new_tags}
            old_ids = {t.id for t in note.tags}

            to_add = new_ids - old_ids
            to_del = old_ids - new_ids

            if to_del:
                await self.db.execute(delete(NoteTag).where(NoteTag.note_id == note_pk, NoteTag.tag_id.in_(to_del)))
            for tid in to_add:
                self.db.add(NoteTag(note_id=note_pk, tag_id=tid))

            changes["tags"] = [t.name for t in new_tags]
            touched = True

        if links is not _UNSET and links is not None:
            await self.db.execute(delete(NoteLink).where(NoteLink.note_id == note_pk))
            for link in links:
                self.db.add(NoteLink(note_id=note_pk, url=link["url"], title=link.get("title")))
            changes["links_count"] = len(links)
            touched = True

        if touched:
            note.updated_at = utc_now()

        try:
            if touched:
                enqueue_outbox_event(
                    self.db,
                    workspace_id=workspace_id,
                    aggregate="note",
                    event_type="note.updated",
                    entity_id=note_pk,
                    payload={"changes": changes},
                )

            await self.db.commit()

        except IntegrityError as err:
            await self.db.rollback()
            raise ConflictError(code="note_conflict", message="Note conflict") from err

        self.db.expire_all()
        note2 = await self.db.scalar(
            select(Note)
            .where(Note.workspace_id == workspace_id, Note.id == note_pk)
            .options(selectinload(Note.tags), selectinload(Note.links))
        )
        assert note2 is not None
        return note2

    async def delete(self, workspace_id: uuid.UUID, note_id: uuid.UUID) -> None:
        note = await self.db.scalar(select(Note).where(Note.workspace_id == workspace_id, Note.id == note_id))
        if not note:
            raise NotFoundError(code="note_not_found", message="Note not found")
        await self.db.delete(note)
        await self.db.commit()
