from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.db import get_db
from ph.domain.schemas.tags import TagCreateIn, TagOut
from ph.domain.services.tags import TagsService
from ph.iam.deps import get_current_workspace

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get(
    "",
    response_model=list[TagOut],
    summary="List Tags",
    description="List tags in current workspace.",
)
async def list_tags(
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[TagOut]:
    ws, _role = ws_role
    tags = await TagsService(db).list(ws.id)
    return [TagOut(id=t.id, name=t.name) for t in tags]


@router.post(
    "",
    response_model=TagOut,
    summary="Create Tag",
    description="Create a tag in current workspace.",
)
async def create_tag(
    payload: TagCreateIn,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> TagOut:
    ws, _role = ws_role
    tag = await TagsService(db).create(ws.id, payload.name)
    return TagOut(id=tag.id, name=tag.name)
