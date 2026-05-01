from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.db import get_db
from ph.domain.schemas.projects import ProjectCreateIn, ProjectOut
from ph.domain.services.projects import ProjectsService
from ph.iam.deps import get_current_workspace

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get(
    "",
    response_model=list[ProjectOut],
    summary="List Projects",
    description="List projects in current workspace.",
)
async def list_projects(
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectOut]:
    ws, _role = ws_role
    items = await ProjectsService(db).list(ws.id)
    return [ProjectOut(id=p.id, name=p.name) for p in items]


@router.post(
    "",
    response_model=ProjectOut,
    summary="Create Project",
    description="Create project in current workspace.",
)
async def create_project(
    payload: ProjectCreateIn,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    ws, _role = ws_role
    p = await ProjectsService(db).create(ws.id, payload.name)
    return ProjectOut(id=p.id, name=p.name)
