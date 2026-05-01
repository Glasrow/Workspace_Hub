from fastapi import HTTPException, status
from jose import JWTError
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.models import Membership, RefreshToken, User, Workspace, WorkspaceRole
from ph.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from ph.shared.time import utc_now


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, username: str, email: str, password: str, workspace_name: str) -> tuple[str, str]:
        exists = await self.db.scalar(
            select(User.id).where(or_(User.email == email, User.username == username))
        )
        if exists:
            raise HTTPException(status_code=409, detail="email or username already registered")

        user = User(username=username, email=email, password_hash=hash_password(password))
        ws = Workspace(name=workspace_name)
        membership = Membership(user=user, workspace=ws, role=WorkspaceRole.owner)

        self.db.add_all([user, ws, membership])
        await self.db.commit()

        access = create_access_token(sub=str(user.id))
        refresh, jti, exp = create_refresh_token(sub=str(user.id))

        self.db.add(RefreshToken(user_id=user.id, jti=jti, expires_at=exp))
        await self.db.commit()

        return access, refresh

    async def login(self, email: str, password: str) -> tuple[str, str]:
        user: User | None = await self.db.scalar(select(User).where(User.email == email))
        if not user or not verify_password(password, user.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="user inactive")

        access = create_access_token(sub=str(user.id))
        refresh, jti, exp = create_refresh_token(sub=str(user.id))

        self.db.add(RefreshToken(user_id=user.id, jti=jti, expires_at=exp))
        await self.db.commit()

        return access, refresh

    async def refresh(self, refresh_jwt: str) -> tuple[str, str]:
        try:
            payload = decode_token(refresh_jwt)
        except JWTError as err:
            raise HTTPException(status_code=401, detail="invalid refresh token") from err

        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="invalid token type")

        user_id = payload.get("sub")
        jti = payload.get("jti")
        if not user_id or not jti:
            raise HTTPException(status_code=401, detail="invalid token payload")

        rt: RefreshToken | None = await self.db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
        if not rt:
            raise HTTPException(status_code=401, detail="refresh token not recognized")
        if rt.revoked_at is not None:
            raise HTTPException(status_code=401, detail="refresh token revoked")
        if rt.expires_at <= utc_now():
            raise HTTPException(status_code=401, detail="refresh token expired")

        # rotate: revoke old token
        rt.revoked_at = utc_now()

        # issue new pair
        access = create_access_token(sub=user_id)
        new_refresh, new_jti, new_exp = create_refresh_token(sub=user_id)

        self.db.add(RefreshToken(user_id=rt.user_id, jti=new_jti, expires_at=new_exp))
        await self.db.commit()

        return access, new_refresh

    async def logout(self, refresh_jwt: str) -> None:
        try:
            payload = decode_token(refresh_jwt)
        except JWTError:
            # logout должен быть идемпотентным: битый токен -> просто считаем "вышел"
            return

        if payload.get("type") != "refresh":
            return

        jti = payload.get("jti")
        if not jti:
            return

        rt: RefreshToken | None = await self.db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
        if rt and rt.revoked_at is None:
            rt.revoked_at = utc_now()
            await self.db.commit()
