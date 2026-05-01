import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.exceptions import ConflictError
from ph.domain.models import Project


def normalize_project_name(name: str) -> str:
    return name.strip()


class ProjectsService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, workspace_id: uuid.UUID) -> list[Project]:
        stmt = (
            select(Project)
            .where(Project.workspace_id == workspace_id)
            .order_by(Project.name.asc())
        )
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def create(self, workspace_id: uuid.UUID, name: str) -> Project:
        n = normalize_project_name(name)
        p = Project(workspace_id=workspace_id, name=n)
        self.db.add(p)
        try:
            await self.db.commit()
        except IntegrityError as err:
            await self.db.rollback()
            # UNIQUE(workspace_id, name) -> конфликт
            raise ConflictError(code="project_conflict", message="Project conflict") from err
        await self.db.refresh(p)
        return p
