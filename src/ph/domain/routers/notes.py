import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.db import get_db
from ph.domain.schemas.notes import NoteCreateIn, NoteOut, NotePatchIn
from ph.domain.services.notes import NotesService
from ph.iam.deps import get_current_user, get_current_workspace

router = APIRouter(prefix="/notes", tags=["notes"])


def to_out(n) -> NoteOut:
    return NoteOut(
        id=n.id,
        title=n.title,
        body=n.body,
        created_at=n.created_at,
        updated_at=n.updated_at,
        tags=[t.name for t in getattr(n, "tags", [])],
        links=[{"url": link.url, "title": link.title} for link in getattr(n, "links", [])],
    )


@router.post(
    "",
    response_model=NoteOut,
    summary="Create Note",
    description="Create a note with optional tags and links in current workspace.",
)
async def create_note(
    payload: NoteCreateIn,
    ws_role=Depends(get_current_workspace),
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NoteOut:
    ws, _ = ws_role
    note = await NotesService(db).create(
        ws.id, user.id, title=payload.title, body=payload.body, tags=payload.tags, links=[link.model_dump() for link in payload.links]
    )
    return to_out(note)


@router.get(
    "",
    response_model=list[NoteOut],
    summary="List Notes",
    description="List notes with optional tag and text search filters plus pagination.",
)
async def list_notes(
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
    tag: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[NoteOut]:
    ws, _ = ws_role
    items = await NotesService(db).list_notes(ws.id, tag=tag, q=q, limit=limit, offset=offset)
    return [to_out(x) for x in items]


@router.get(
    "/{note_id}",
    response_model=NoteOut,
    summary="Get Note",
    description="Get note by id in current workspace.",
)
async def get_note(
    note_id: uuid.UUID,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> NoteOut:
    ws, _ = ws_role
    note = await NotesService(db).get(ws.id, note_id)
    return to_out(note)


@router.patch(
    "/{note_id}",
    response_model=NoteOut,
    summary="Patch Note",
    description="Partially update note fields; omitted fields are preserved.",
)
async def patch_note(
    note_id: uuid.UUID,
    payload: NotePatchIn,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> NoteOut:
    ws, _ = ws_role
    data = payload.model_dump(exclude_unset=True)
    note = await NotesService(db).patch(ws.id, note_id, **data)
    return to_out(note)


@router.delete(
    "/{note_id}",
    summary="Delete Note",
    description="Delete note by id in current workspace.",
)
async def delete_note(
    note_id: uuid.UUID,
    ws_role=Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ws, _ = ws_role
    await NotesService(db).delete(ws.id, note_id)
    return {"ok": True}
