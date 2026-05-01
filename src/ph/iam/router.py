from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ph.api.docs import (
    HTTP_401_MISSING_REFRESH_COOKIE_EXAMPLE,
    VALIDATION_ERROR_EXAMPLE,
    error_response_doc,
)
from ph.core.config import settings
from ph.core.db import get_db
from ph.core.models import Membership, User, Workspace
from ph.iam.deps import get_current_user
from ph.iam.schemas import LoginIn, MembershipOut, RegisterIn, TokenOut, UserOut, WorkspaceOut
from ph.iam.service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,  # "lax" обычно ок
        domain=settings.refresh_cookie_domain,
        path="/api/v1/auth",
    )

def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        domain=settings.refresh_cookie_domain,
        path="/api/v1/auth",
    )

@router.post(
    "/register",
    response_model=TokenOut,
    summary="Register User",
    description="Create a user, bootstrap first workspace membership, and return access token.",
)
async def register(payload: RegisterIn, response: Response, db: AsyncSession = Depends(get_db)) -> TokenOut:
    svc = AuthService(db)
    access, refresh = await svc.register(
        username=payload.username,
        email=payload.email,
        password=payload.password,
        workspace_name=payload.workspace_name,
    )
    set_refresh_cookie(response, refresh)
    return TokenOut(access_token=access)

@router.post(
    "/login",
    response_model=TokenOut,
    summary="Login",
    description="Authenticate user and issue access token plus refresh cookie.",
)
async def login(payload: LoginIn, response: Response, db: AsyncSession = Depends(get_db)) -> TokenOut:
    svc = AuthService(db)
    access, refresh = await svc.login(payload.email, payload.password)
    set_refresh_cookie(response, refresh)
    return TokenOut(access_token=access)

@router.post(
    "/refresh",
    response_model=TokenOut,
    summary="Refresh Access Token",
    description="Rotate refresh token and issue a fresh access token.",
    responses={
        401: error_response_doc(
            "Unauthorized (missing or invalid refresh cookie).",
            HTTP_401_MISSING_REFRESH_COOKIE_EXAMPLE,
        ),
        422: error_response_doc(
            "Validation error.",
            VALIDATION_ERROR_EXAMPLE,
        ),
    },
)
async def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=settings.refresh_cookie_name),
    db: AsyncSession = Depends(get_db),
) -> TokenOut:
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing refresh cookie")

    svc = AuthService(db)
    access, new_refresh = await svc.refresh(refresh_token)
    set_refresh_cookie(response, new_refresh)
    return TokenOut(access_token=access)

@router.post(
    "/logout",
    summary="Logout",
    description="Revoke refresh token (if present) and clear refresh cookie.",
)
async def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=settings.refresh_cookie_name),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if refresh_token:
        svc = AuthService(db)
        await svc.logout(refresh_token)
    clear_refresh_cookie(response)
    return {"status": "ok"}

@router.get(
    "/me",
    response_model=UserOut,
    summary="Current User",
    description="Return current authenticated user profile.",
)
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(id=user.id, username=user.username, email=user.email)

@router.get(
    "/workspaces",
    response_model=list[MembershipOut],
    summary="List My Workspaces",
    description="List workspaces where the current user has membership and role.",
)
async def my_workspaces(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MembershipOut]:
    stmt = (
        select(Workspace, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user.id)
        .order_by(Workspace.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()

    return [
        MembershipOut(
            workspace=WorkspaceOut(id=ws.id, name=ws.name),
            role=role,
        )
        for ws, role in rows
    ]
