import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    ACCESS_COOKIE,
    DUMMY_HASH,
    REFRESH_COOKIE,
    AuthContext,
    create_access_token,
    get_auth,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.db.session import get_db, get_public_db
from app.models.audit import AuditAction
from app.models.office import AuthSession, Office, OfficeStatus, User
from app.schemas.auth import ChangePasswordIn, LoginIn, MeOut
from app.services.audit import audit_update, snapshot, write_audit

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_PATH = "/api/auth"
LOGIN_FAILED = "Invalid email or password"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    common = {"httponly": True, "secure": settings.cookie_secure, "samesite": "strict"}
    response.set_cookie(ACCESS_COOKIE, access, max_age=settings.access_token_minutes * 60, path="/", **common)
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=settings.refresh_token_days * 86400,
                        path=REFRESH_PATH, **common)


def clear_auth_cookies(response: Response) -> None:
    common = {"httponly": True, "secure": settings.cookie_secure, "samesite": "strict"}
    response.delete_cookie(ACCESS_COOKIE, path="/", **common)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, **common)


def unauthorized(detail: str = "Not authenticated") -> JSONResponse:
    response = JSONResponse({"detail": detail}, status_code=status.HTTP_401_UNAUTHORIZED)
    clear_auth_cookies(response)
    return response


def revoke_user_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def start_session(db: Session, user: User, request: Request, response: Response) -> None:
    refresh = new_refresh_token()
    session = AuthSession(
        id=uuid.uuid4(),
        office_id=user.office_id,
        user_id=user.id,
        refresh_token_hash=hash_token(refresh),
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
        user_agent=(request.headers.get("user-agent") or "")[:500] or None,
        ip_address=request.client.host[:45] if request.client else None,
    )
    db.add(session)
    access = create_access_token(user.id, user.office_id, user.role, session.id, user.must_change_password)
    set_auth_cookies(response, access, refresh)


def login_failed(db: Session, user: User, reason: str) -> JSONResponse:
    write_audit(db, office_id=user.office_id, user_id=user.id, table_name="users", record_id=user.id,
                action=AuditAction.login_failure, after={"reason": reason})
    db.commit()
    return unauthorized(LOGIN_FAILED)


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_public_db)):
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    if user is None:
        verify_password(DUMMY_HASH, body.password)
        return unauthorized(LOGIN_FAILED)

    password_ok = verify_password(user.password_hash, body.password)
    now = utcnow()
    office = db.get(Office, user.office_id)

    if not user.is_active or office is None or office.status != OfficeStatus.active:
        return login_failed(db, user, "inactive")
    if user.locked_until is not None and aware(user.locked_until) > now:
        return login_failed(db, user, "locked")
    if not password_ok:
        user.failed_login_count += 1
        if user.failed_login_count >= settings.lockout_attempts:
            user.failed_login_count = 0
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
        return login_failed(db, user, "wrong_password")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    start_session(db, user, request, response)
    write_audit(db, office_id=user.office_id, user_id=user.id, table_name="users", record_id=user.id,
                action=AuditAction.login_success)
    db.commit()
    return me_out(db, user)


@router.post("/refresh", response_model=MeOut)
def refresh(
    request: Request,
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_public_db),
):
    if not refresh_token:
        return unauthorized()
    session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(refresh_token)))
    if session is None:
        return unauthorized()
    if session.revoked_at is not None:
        revoke_user_sessions(db, session.user_id)
        db.commit()
        return unauthorized()
    if aware(session.expires_at) <= utcnow():
        return unauthorized()

    user = db.get(User, session.user_id)
    office = db.get(Office, session.office_id)
    if (user is None or not user.is_active or user.deleted_at is not None
            or office is None or office.status != OfficeStatus.active):
        revoke_user_sessions(db, session.user_id)
        db.commit()
        return unauthorized()

    session.revoked_at = utcnow()
    start_session(db, user, request, response)
    db.commit()
    return me_out(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_public_db),
):
    if refresh_token:
        db.execute(
            update(AuthSession)
            .where(AuthSession.refresh_token_hash == hash_token(refresh_token), AuthSession.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        db.commit()
    clear_auth_cookies(response)


def me_out(db: Session, user: User) -> dict:
    """The logged-in user, with the office name so the interface can show it."""
    data = MeOut.model_validate(user).model_dump()
    data["office_name"] = db.scalar(select(Office.name).where(Office.id == user.office_id))
    return data


def current_user(db: Session, auth: AuthContext) -> User:
    user = db.scalar(select(User).where(
        User.id == auth.user_id,
        User.office_id == auth.office_id,
        User.deleted_at.is_(None),
        User.is_active.is_(True),
    ))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


@router.get("/me", response_model=MeOut)
def me(auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return me_out(db, current_user(db, auth))


@router.post("/change-password", response_model=MeOut)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    user = current_user(db, auth)
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "New password must be different")

    before = snapshot(user)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.updated_by = auth.user_id
    revoke_user_sessions(db, user.id)
    start_session(db, user, request, response)
    audit_update(db, auth, user, before, extra={"password_changed": True})
    db.commit()
    return me_out(db, user)
