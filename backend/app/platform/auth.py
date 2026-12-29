"""The owner's login. Nothing here is shared with the offices' logins: other tables, another cookie."""
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.auth import aware, client_address, client_browser, too_many_attempts
from app.core import rate_limit
from app.core.config import settings
from app.core.security import DUMMY_HASH, hash_token, not_authenticated, verify_password
from app.platform.codes import matching_step
from app.platform.db import get_platform_db
from app.platform.models import Owner, OwnerSession, PlatformLog
from app.platform.schemas import OwnerLoginIn, OwnerOut

router = APIRouter()

COOKIE = "owner_session"
COOKIE_PATH = "/api/platform"
LOGIN_FAILED = "Invalid email, password or code"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def write_log(db: Session, owner_id: uuid.UUID | None, action: str, office_id: uuid.UUID | None = None,
              **details) -> None:
    db.add(PlatformLog(at=utcnow(), owner_id=owner_id, action=action, office_id=office_id, details=details or None))


def get_owner(owner_session: str | None = Cookie(default=None), db: Session = Depends(get_platform_db)) -> Owner:
    owner = None if not owner_session else db.scalar(
        select(Owner).join(OwnerSession, OwnerSession.owner_id == Owner.id)
        .where(OwnerSession.token_hash == hash_token(owner_session), OwnerSession.revoked_at.is_(None),
               OwnerSession.expires_at > utcnow(), Owner.is_active.is_(True)))
    if owner is None:
        raise not_authenticated()
    return owner


@router.post("/login", response_model=OwnerOut)
def login(body: OwnerLoginIn, request: Request, response: Response, db: Session = Depends(get_platform_db)):
    address = client_address(request) or "unknown"
    wait = rate_limit.take(f"owner:{address}", limit=10)
    if wait:
        return too_many_attempts(wait)
    refused = JSONResponse({"detail": LOGIN_FAILED}, status_code=status.HTTP_401_UNAUTHORIZED)
    email = body.email.strip().lower()
    found = db.execute(select(Owner.id, Owner.password_hash).where(Owner.email == email)).first()
    db.commit()  # do not hold a connection during the slow password check
    password_ok = verify_password(found.password_hash if found else DUMMY_HASH, body.password)
    if found is None:
        return refused
    owner = db.scalar(select(Owner).where(Owner.id == found.id).with_for_update())
    now = utcnow()
    locked = owner.locked_until is not None and aware(owner.locked_until) > now
    step = matching_step(owner.code_secret, body.code, after=owner.last_code_step)
    seen = {"ip_address": address, "user_agent": client_browser(request)}
    if not owner.is_active or locked or not password_ok or step is None:
        if not locked:
            owner.failed_login_count += 1
            if owner.failed_login_count >= settings.lockout_attempts:
                owner.failed_login_count = 0
                owner.locked_until = now + timedelta(minutes=settings.lockout_minutes)
        write_log(db, owner.id, "login_failure", **seen)
        db.commit()
        return refused

    owner.failed_login_count, owner.locked_until = 0, None
    owner.last_code_step, owner.last_login_at = step, now
    token = secrets.token_urlsafe(32)
    db.add(OwnerSession(owner_id=owner.id, token_hash=hash_token(token), created_at=now,
                        expires_at=now + timedelta(hours=settings.owner_session_hours)))
    write_log(db, owner.id, "login_success", **seen)
    db.commit()
    rate_limit.give_back(f"owner:{address}")
    response.set_cookie(COOKIE, token, max_age=settings.owner_session_hours * 3600, path=COOKIE_PATH,
                        httponly=True, secure=settings.cookie_secure, samesite="strict")
    return owner


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, owner_session: str | None = Cookie(default=None),
           db: Session = Depends(get_platform_db)):
    if owner_session:
        db.execute(update(OwnerSession)
                   .where(OwnerSession.token_hash == hash_token(owner_session), OwnerSession.revoked_at.is_(None))
                   .values(revoked_at=utcnow()))
        db.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True, secure=settings.cookie_secure, samesite="strict")


@router.get("/me", response_model=OwnerOut)
def me(owner: Owner = Depends(get_owner)):
    return owner
