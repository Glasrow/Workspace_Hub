import uuid
from datetime import datetime, timedelta
from typing import Any

from jose import jwt
from passlib.context import CryptContext

from ph.core.config import settings
from ph.shared.time import utc_now

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(raw: str) -> str:
    return pwd_context.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(raw, hashed)
    except ValueError:
        return False


def create_access_token(sub: str) -> str:
    exp = utc_now() + timedelta(minutes=settings.access_ttl_minutes)
    payload: dict[str, Any] = {"sub": sub, "exp": exp, "type": "access"}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_alg)


def create_refresh_token(sub: str) -> tuple[str, str, datetime]:
    """
    Возвращаем: (token, jti, expires_at)
    """
    jti = str(uuid.uuid4())
    exp = utc_now() + timedelta(days=settings.refresh_ttl_days)
    payload: dict[str, Any] = {"sub": sub, "jti": jti, "exp": exp, "type": "refresh"}
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_alg)
    return token, jti, exp


def decode_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_alg])
