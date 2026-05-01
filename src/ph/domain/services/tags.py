import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.exceptions import ConflictError
from ph.domain.models import Tag
from ph.domain.normalizers import normalize_tag


class TagsService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, workspace_id: uuid.UUID) -> list[Tag]:
        stmt = select(Tag).where(Tag.workspace_id == workspace_id).order_by(Tag.name.asc())
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def create(self, workspace_id: uuid.UUID, name: str) -> Tag:
        norm = normalize_tag(name)

        if not norm:
            raise HTTPException(status_code=422, detail="tag name cannot be empty")

        tag = Tag(workspace_id=workspace_id, name=norm)
        self.db.add(tag)
        try:
            await self.db.commit()
        except IntegrityError as err:
            await self.db.rollback()
            raise ConflictError(code="tag_conflict", message="Tag conflict") from err

        await self.db.refresh(tag)
        return tag
