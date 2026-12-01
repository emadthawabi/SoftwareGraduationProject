import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Cookie, Depends, HTTPException, status

from app.core.config import settings
from app.models.office import UserRole

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class AuthContext:
    user_id: uuid.UUID
    office_id: uuid.UUID
    role: UserRole
    session_id: uuid.UUID
    must_change_password: bool


def create_access_token(user_id: uuid.UUID, office_id: uuid.UUID, role: UserRole,
                        session_id: uuid.UUID, must_change_password: bool) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "office": str(office_id),
        "role": role.value,
        "sid": str(session_id),
        "mcp": must_change_password,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> AuthContext:
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["exp", "sub", "office", "role", "sid", "type"]},
    )
    if payload["type"] != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return AuthContext(
        user_id=uuid.UUID(payload["sub"]),
        office_id=uuid.UUID(payload["office"]),
        role=UserRole(payload["role"]),
        session_id=uuid.UUID(payload["sid"]),
        must_change_password=bool(payload.get("mcp", False)),
    )


def get_auth(access_token: str | None = Cookie(default=None)) -> AuthContext:
    if not access_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        return decode_access_token(access_token)
    except (jwt.InvalidTokenError, ValueError, KeyError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")


def require_password_changed(auth: AuthContext = Depends(get_auth)) -> AuthContext:
    if auth.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password change required")
    return auth


def require_admin(auth: AuthContext = Depends(require_password_changed)) -> AuthContext:
    if auth.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    return auth