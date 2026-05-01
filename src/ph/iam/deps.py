import uuid
from collections.abc import Callable

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.db import get_db
from ph.core.models import Membership, User, Workspace, WorkspaceRole
from ph.core.security import decode_token

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


ROLE_ORDER = {
    WorkspaceRole.member: 1,
    WorkspaceRole.admin: 2,
    WorkspaceRole.owner: 3,
}


async def get_current_user(
    token: str = Depends(oauth2),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise ValueError("wrong token type")
        user_id = payload.get("sub")
        uid = uuid.UUID(user_id)
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token") from err

    user = await db.scalar(select(User).where(User.id == uid))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user not found")
    return user


async def get_current_workspace(
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> tuple[Workspace, WorkspaceRole]:
    if not x_workspace_id:
        raise HTTPException(status_code=400, detail="missing X-Workspace-Id")
    try:
        ws_id = uuid.UUID(x_workspace_id)
    except Exception as err:
        raise HTTPException(status_code=400, detail="invalid workspace id") from err

    stmt = (
        select(Workspace, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user.id, Workspace.id == ws_id)
    )
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(status_code=403, detail="no access to workspace")

    ws, role = row
    return ws, role

def require_min_role(min_role: WorkspaceRole) -> Callable:
    async def _dep(ws_role=Depends(get_current_workspace)):
        _, role = ws_role
        if ROLE_ORDER[role] < ROLE_ORDER[min_role]:
            raise HTTPException(status_code=403, detail="insufficient role")
        return ws_role
    return _dep
