import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import rate_limit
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
    is_read_only,
    new_refresh_token,
    not_authenticated,
    verify_password,
)
from app.db.session import get_db, get_public_db, office_of_email, office_of_token, use_office
from app.models.audit import AuditAction
from app.models.office import AuthSession, Office, OfficeStatus, User
from app.schemas.auth import ChangePasswordIn, LoginIn, MeOut
from app.schemas.user import require_good_password
from app.services.audit import audit_update, snapshot, write_audit

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_PATH = "/api/auth"
LOGIN_FAILED = "Invalid email or password"
logger = logging.getLogger(__name__)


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


def too_many_attempts(wait: int) -> JSONResponse:
    return JSONResponse({"detail": "Too many attempts, try again later"},
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS, headers={"Retry-After": str(wait)})


def client_address(request: Request) -> str | None:
    return request.client.host[:45] if request.client else None


def client_browser(request: Request) -> str | None:
    return (request.headers.get("user-agent") or "")[:500] or None


def lock_user(db: Session, user_id: uuid.UUID) -> User | None:
    """The user row, read again and locked until the commit. Login, refresh, change-password, reset
    and deactivate all take it, so no new session can slip past a revocation happening meanwhile.
    key_share: rows that only point at the user can still be added."""
    return db.scalar(select(User).where(User.id == user_id)
                     .with_for_update(key_share=True).execution_options(populate_existing=True))


def revoke_user_sessions(db: Session, user_id: uuid.UUID, reason: str) -> None:
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow(), revoked_reason=reason)
    )


def start_session(db: Session, user: User, request: Request, response: Response,
                  started_at: datetime | None = None) -> None:
    """A new refresh token. started_at is carried over by a refresh, and empty for a login."""
    refresh = new_refresh_token()
    now = utcnow()
    started_at = aware(started_at) or now
    session = AuthSession(
        id=uuid.uuid4(),
        office_id=user.office_id,
        user_id=user.id,
        refresh_token_hash=hash_token(refresh),
        started_at=started_at,
        expires_at=min(now + timedelta(days=settings.refresh_token_days),
                       started_at + timedelta(days=settings.session_max_days)),
        user_agent=client_browser(request),
        ip_address=client_address(request),
    )
    db.add(session)
    access = create_access_token(user.id, user.office_id, user.role, session.id, user.must_change_password)
    set_auth_cookies(response, access, refresh)


def audit_user_event(db: Session, user: User, action: AuditAction, request: Request, **details) -> None:
    write_audit(db, office_id=user.office_id, user_id=user.id, table_name="users", record_id=user.id,
                action=action, after={**details, "ip_address": client_address(request),
                                      "user_agent": client_browser(request)})


def count_failure(db: Session, user: User) -> bool:
    """One more wrong password; True when that locked the account. Added up by the database, so
    guesses sent at the same moment are all counted."""
    count = db.execute(
        update(User).where(User.id == user.id)
        .values(failed_login_count=User.failed_login_count + 1)
        .returning(User.failed_login_count)
    ).scalar_one()
    if count < settings.lockout_attempts:
        return False
    db.execute(update(User).where(User.id == user.id).values(
        failed_login_count=0, locked_until=utcnow() + timedelta(minutes=settings.lockout_minutes)))
    return True


def login_failed(db: Session, user: User, request: Request, reason: str) -> JSONResponse:
    audit_user_event(db, user, AuditAction.login_failure, request, reason=reason)
    db.commit()
    return unauthorized(LOGIN_FAILED)


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_public_db)):
    address = client_address(request) or "unknown"
    wait = rate_limit.take(address)
    if wait:
        return too_many_attempts(wait)
    email = body.email.strip().lower()
    user, office_id = None, office_of_email(db, email)
    if office_id is not None:
        use_office(db, office_id)
        user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    db.commit()  # do not hold a database connection while waiting for the password check
    if user is None:
        verify_password(DUMMY_HASH, body.password)
        logger.warning("Failed login for an unknown email from %s", address)
        return unauthorized(LOGIN_FAILED)

    checked_hash = user.password_hash
    password_ok = verify_password(checked_hash, body.password)
    # Read again under the lock: a lockout, reset or deactivation may have happened during the check.
    user = lock_user(db, user.id)
    now = utcnow()
    office = db.get(Office, user.office_id)

    if not user.is_active or office is None or office.status == OfficeStatus.suspended:
        return login_failed(db, user, request, "inactive")
    if user.locked_until is not None and aware(user.locked_until) > now:
        return login_failed(db, user, request, "locked")
    if not password_ok or user.password_hash != checked_hash:
        count_failure(db, user)
        return login_failed(db, user, request, "wrong_password")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    start_session(db, user, request, response)
    write_audit(db, office_id=user.office_id, user_id=user.id, table_name="users", record_id=user.id,
                action=AuditAction.login_success)
    db.commit()
    rate_limit.give_back(address)
    return me_out(db, user)


def find_session(db: Session, refresh_token: str) -> AuthSession | None:
    token_hash = hash_token(refresh_token)
    office_id = office_of_token(db, token_hash)
    if office_id is None:
        return None
    use_office(db, office_id)
    return db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == token_hash))


def revoked_token(db: Session, session: AuthSession, user: User, request: Request,
                  address: str) -> JSONResponse:
    """A refresh token that no longer works was sent again."""
    if session.revoked_reason != "rotated":  # logged out, password changed...: nothing suspicious
        return unauthorized()
    if utcnow() - aware(session.revoked_at) <= timedelta(seconds=settings.refresh_grace_seconds):
        # Another tab was a moment faster. Its new cookies are the browser's, so touch none:
        # the caller just repeats its request.
        rate_limit.give_back(address)
        return JSONResponse({"detail": "Refresh already done"}, status_code=status.HTTP_409_CONFLICT)
    # Someone kept a used token: it may be stolen, so end every session.
    revoke_user_sessions(db, user.id, "reuse")
    audit_user_event(db, user, AuditAction.token_reuse, request)
    db.commit()
    return unauthorized()


@router.post("/refresh", response_model=MeOut)
def refresh(
    request: Request,
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_public_db),
):
    if not refresh_token:  # a visitor who never logged in: not a guess, not counted
        return unauthorized()
    address = client_address(request) or "unknown"
    wait = rate_limit.take(address)
    if wait:
        return too_many_attempts(wait)
    by_token = select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(refresh_token))
    session = find_session(db, refresh_token)
    if session is None:
        return unauthorized()
    user = lock_user(db, session.user_id)
    session = db.scalar(by_token.execution_options(populate_existing=True))  # as it is now, under the lock
    if session.revoked_at is not None:
        return revoked_token(db, session, user, request, address)
    now = utcnow()
    if (aware(session.expires_at) <= now
            or aware(session.started_at) + timedelta(days=settings.session_max_days) <= now):
        return unauthorized()

    office = db.get(Office, session.office_id)
    if (not user.is_active or user.deleted_at is not None
            or office is None or office.status == OfficeStatus.suspended):
        revoke_user_sessions(db, user.id, "admin")
        db.commit()
        return unauthorized()

    # Only one request can turn a live token into a used one.
    rotated = db.execute(
        update(AuthSession)
        .where(AuthSession.id == session.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason="rotated")
        .execution_options(synchronize_session=False)
    ).rowcount
    if rotated != 1:
        db.refresh(session)
        return revoked_token(db, session, user, request, address)
    start_session(db, user, request, response, started_at=session.started_at)
    db.commit()
    rate_limit.give_back(address)
    return me_out(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_public_db),
):
    if refresh_token:
        by_token = select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(refresh_token))
        session = find_session(db, refresh_token)
        if session is not None:
            user = lock_user(db, session.user_id)
            session = db.scalar(by_token.execution_options(populate_existing=True))
            if session.revoked_reason == "rotated":
                # A refresh was a moment faster: end the session it made, which has the same start.
                session = db.scalar(select(AuthSession).where(
                    AuthSession.user_id == user.id, AuthSession.started_at == session.started_at,
                    AuthSession.revoked_at.is_(None)))
        if session is not None and session.revoked_at is None:
            session.revoked_at = utcnow()
            session.revoked_reason = "logout"
            audit_user_event(db, user, AuditAction.logout, request)
            db.commit()
    clear_auth_cookies(response)


def me_out(db: Session, user: User) -> dict:
    """The logged-in user, with the office name so the interface can show it."""
    data = MeOut.model_validate(user).model_dump()
    office = db.get(Office, user.office_id)
    data.update(office_name=office.name, office_status=office.status, office_ends_on=office.ends_on,
                read_only=is_read_only(office.status, office.ends_on))
    return data


@router.get("/me", response_model=MeOut)
def me(auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    return me_out(db, db.get(User, auth.user_id))


@router.post("/change-password", response_model=MeOut)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
):
    user = lock_user(db, auth.user_id)
    # get_auth ran before the lock: a reset or deactivation may have ended this session since.
    session = db.scalar(select(AuthSession).where(
        AuthSession.id == auth.session_id, AuthSession.revoked_at.is_(None)))
    if session is None:
        raise not_authenticated()
    if not verify_password(user.password_hash, body.current_password):
        locked = count_failure(db, user)
        audit_user_event(db, user, AuditAction.login_failure, request, reason="wrong_current_password")
        if locked:  # too many guesses: whoever holds this session has to log in again
            session.revoked_at = utcnow()
            session.revoked_reason = "password"
            db.commit()
            return unauthorized()
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "New password must be different")
    require_good_password(body.new_password, user.email, user.name, "new_password")

    before = snapshot(user)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.failed_login_count = 0
    user.updated_by = auth.user_id
    revoke_user_sessions(db, user.id, "password")
    start_session(db, user, request, response)
    audit_update(db, auth, user, before, extra={"password_changed": True})
    db.commit()
    return me_out(db, user)
