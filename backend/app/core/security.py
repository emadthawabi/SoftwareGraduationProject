import hashlib
import secrets
import threading
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.office import AuthSession, Office, OfficeStatus, User, UserRole

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"

_hasher = PasswordHasher()
# Each hash or check takes 64 MB: without a limit, anonymous logins could use gigabytes.
_password_slots = threading.BoundedSemaphore(settings.password_checks_at_once)


def hash_password(password: str) -> str:
    with _password_slots:
        return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        with _password_slots:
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


def not_authenticated() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")


def read_token(access_token: str | None = Cookie(default=None)) -> AuthContext:
    """What the signed cookie says. Not enough on its own: get_auth checks it against the database."""
    if not access_token:
        raise not_authenticated()
    try:
        return decode_access_token(access_token)
    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError, AttributeError):
        raise not_authenticated()


def request_session() -> Iterator[Session]:
    """The one database session of a request: the login check and the endpoint share it."""
    from app.db.session import SessionLocal  # here, because app.db.session imports this module

    with SessionLocal() as session:
        yield session


def office_today() -> date:
    return datetime.now(ZoneInfo(settings.office_timezone)).date()


def is_read_only(office_status: OfficeStatus, ends_on: date | None) -> bool:
    """A trial or subscription that ended leaves the office readable: a lawyer who cannot open the
    files could miss a court date. Only the owner of the platform locks an office out (suspended)."""
    return office_status == OfficeStatus.read_only or (ends_on is not None and ends_on < office_today())


# What a read-only office may still send.
ALWAYS_ALLOWED = {"/api/auth/change-password"}


def get_auth(request: Request, token: AuthContext = Depends(read_token),
             db: Session = Depends(request_session)) -> AuthContext:
    """Checked on every request, so that logout, deactivation, a role change or a suspended office
    take effect at once and not only when the access token expires."""
    db.info["office_id"] = token.office_id  # before the first query: it opens the transaction
    user = db.execute(
        select(User.role, User.must_change_password, Office.status, Office.ends_on)
        .join(AuthSession, AuthSession.user_id == User.id)
        .join(Office, Office.id == User.office_id)
        .where(
            AuthSession.id == token.session_id,
            AuthSession.office_id == token.office_id,
            AuthSession.revoked_at.is_(None),
            User.id == token.user_id,
            User.office_id == token.office_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            Office.status != OfficeStatus.suspended,
        )
    ).first()
    if user is None:
        raise not_authenticated()
    if (request.method not in ("GET", "HEAD") and request.url.path not in ALWAYS_ALLOWED
            and is_read_only(user.status, user.ends_on)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The office is read-only")
    # The database, not the token, says what the user may do now.
    return replace(token, role=user.role, must_change_password=user.must_change_password)


def require_password_changed(auth: AuthContext = Depends(get_auth)) -> AuthContext:
    if auth.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password change required")
    return auth


def require_admin(auth: AuthContext = Depends(require_password_changed)) -> AuthContext:
    if auth.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    return auth