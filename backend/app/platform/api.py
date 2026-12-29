"""The owner pages: trial requests, offices and their state, and what was done.

An office is shown only by its name, state and three totals: users, storage, last login.
"""
import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import client_address, too_many_attempts
from app.core import rate_limit
from app.core.config import settings
from app.core.security import is_read_only
from app.db.session import get_public_db, office_of_email, use_office
from app.models.office import Office, OfficeStatus, User
from app.models.shared import Attachment
from app.platform import auth
from app.platform.auth import get_owner, utcnow, write_log
from app.platform.db import get_platform_db
from app.platform.models import Owner, PlatformLog, TrialRequest, TrialStatus
from app.platform.schemas import (
    LogRow, NewOfficeIn, OfficeStateIn, PlatformOffice, PlatformOfficeDetail, RejectIn, TrialRequestIn,
    TrialRequestOut,
)
from app.schemas.user import require_good_password
from app.services.new_office import fill_new_office, make_office

logger = logging.getLogger(__name__)
public_router = APIRouter(tags=["public"])
router = APIRouter(prefix="/platform", tags=["platform"])
router.include_router(auth.router)

NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Not found")


@public_router.post("/trial-requests", status_code=status.HTTP_201_CREATED)
def ask_for_a_trial(body: TrialRequestIn, request: Request, db: Session = Depends(get_public_db)):
    """Open to everybody. The answer is always the same, so it tells nothing about who asked before."""
    wait = rate_limit.take(f"trial:{client_address(request)}", limit=settings.trial_requests_per_ip)
    if wait:
        return too_many_attempts(wait)
    if body.website:
        logger.info("A trial request with the hidden field filled in was dropped")
        return {"status": "received"}
    db.add(TrialRequest(**body.model_dump(exclude={"website"}), created_at=utcnow()))
    db.commit()
    return {"status": "received"}


# ----- trial requests -----

@router.get("/requests", response_model=list[TrialRequestOut])
def list_requests(status_filter: TrialStatus = Query(default=TrialStatus.new, alias="status"),
                  limit: int = Query(default=100, ge=1, le=200), offset: int = Query(default=0, ge=0, le=1_000_000),
                  _: Owner = Depends(get_owner), db: Session = Depends(get_platform_db)):
    # the one waiting longest first; decided ones: the newest first
    order = TrialRequest.created_at if status_filter == TrialStatus.new else TrialRequest.decided_at.desc()
    return db.scalars(select(TrialRequest).where(TrialRequest.status == status_filter)
                      .order_by(order, TrialRequest.id).limit(limit).offset(offset)).all()


def open_request(db: Session, request_id: uuid.UUID) -> TrialRequest:
    item = db.scalar(select(TrialRequest).where(TrialRequest.id == request_id).with_for_update())
    if item is None:
        raise NOT_FOUND
    if item.status != TrialStatus.new:
        raise HTTPException(status.HTTP_409_CONFLICT, "This request was already answered")
    return item


def create_office(db: Session, owner: Owner, body: NewOfficeIn) -> Office:
    require_good_password(body.temporary_password, body.admin_email, body.admin_name, "temporary_password")
    if body.status == OfficeStatus.trial and body.ends_on is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A trial needs its last day")
    if office_of_email(db, body.admin_email) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already in use")
    office = make_office(body.office_name, body.status, body.ends_on, body.phone)
    db.add(office)
    try:
        db.flush()
        use_office(db, office.id)
        fill_new_office(db, office, body.admin_name, body.admin_email, body.temporary_password,
                        must_change_password=True)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already in use")
    write_log(db, owner.id, "office_created", office.id, status=office.status.value,
              ends_on=office.ends_on.isoformat() if office.ends_on else None)
    return office


@router.post("/requests/{request_id}/accept", response_model=PlatformOffice, status_code=status.HTTP_201_CREATED)
def accept_request(request_id: uuid.UUID, body: NewOfficeIn, owner: Owner = Depends(get_owner),
                   db: Session = Depends(get_platform_db)):
    item = open_request(db, request_id)
    office = create_office(db, owner, body)
    item.status, item.office_id, item.decided_at = TrialStatus.accepted, office.id, utcnow()
    db.commit()
    return office_row(office, office_stats(db))


@router.post("/requests/{request_id}/reject", response_model=TrialRequestOut)
def reject_request(request_id: uuid.UUID, body: RejectIn, owner: Owner = Depends(get_owner),
                   db: Session = Depends(get_platform_db)):
    item = open_request(db, request_id)
    item.status, item.note, item.decided_at = TrialStatus.rejected, body.note, utcnow()
    write_log(db, owner.id, "request_rejected", office=item.office_name)
    db.commit()
    return item


# ----- offices -----

def office_stats(db: Session) -> dict[uuid.UUID, tuple[int, int, datetime | None]]:
    """Users, bytes stored and last login of every office. On PostgreSQL a function of migration 0009
    gives these totals: this role cannot read the tables they come from."""
    if db.get_bind().dialect.name == "postgresql":
        rows = db.execute(text("SELECT office_id, users, storage_bytes, last_login_at FROM platform_office_stats()"))
        return {row.office_id: (row.users, int(row.storage_bytes), row.last_login_at) for row in rows}
    files = dict(db.execute(select(Attachment.office_id, func.sum(Attachment.size_bytes))
                            .group_by(Attachment.office_id)).all())
    rows = db.execute(select(User.office_id, func.count().filter(User.is_active.is_(True)), func.max(User.last_login_at))
                      .group_by(User.office_id)).all()
    return {office_id: (int(users), int(files.get(office_id, 0)), last) for office_id, users, last in rows}


def office_row(office: Office, stats: dict) -> dict:
    users, storage_bytes, last_login_at = stats.get(office.id, (0, 0, None))
    return {"id": office.id, "name": office.name, "phone": office.phone, "status": office.status,
            "ends_on": office.ends_on, "read_only": is_read_only(office.status, office.ends_on),
            "created_at": office.created_at, "users": users, "storage_bytes": storage_bytes,
            "last_login_at": last_login_at}


@router.get("/offices", response_model=list[PlatformOffice])
def list_offices(_: Owner = Depends(get_owner), db: Session = Depends(get_platform_db)):
    stats = office_stats(db)
    return [office_row(office, stats) for office in db.scalars(select(Office).order_by(Office.name, Office.id))]


@router.post("/offices", response_model=PlatformOffice, status_code=status.HTTP_201_CREATED)
def add_office(body: NewOfficeIn, owner: Owner = Depends(get_owner), db: Session = Depends(get_platform_db)):
    office = create_office(db, owner, body)
    db.commit()
    return office_row(office, office_stats(db))


def log_rows(db: Session, office_id: uuid.UUID | None, limit: int, offset: int = 0) -> list[dict]:
    query = (select(PlatformLog, Owner.name, Office.name).outerjoin(Owner, Owner.id == PlatformLog.owner_id)
             .outerjoin(Office, Office.id == PlatformLog.office_id))
    if office_id is not None:
        query = query.where(PlatformLog.office_id == office_id)
    rows = db.execute(query.order_by(PlatformLog.at.desc(), PlatformLog.id).limit(limit).offset(offset)).all()
    return [{"id": row.id, "at": row.at, "owner_name": owner_name, "action": row.action,
             "office_id": row.office_id, "office_name": office_name, "details": row.details}
            for row, owner_name, office_name in rows]


@router.get("/offices/{office_id}", response_model=PlatformOfficeDetail)
def get_office(office_id: uuid.UUID, _: Owner = Depends(get_owner), db: Session = Depends(get_platform_db)):
    office = db.get(Office, office_id)
    if office is None:
        raise NOT_FOUND
    request = db.scalar(select(TrialRequest).where(TrialRequest.office_id == office_id))
    return {**office_row(office, office_stats(db)), "request": request, "log": log_rows(db, office_id, 50)}


@router.patch("/offices/{office_id}", response_model=PlatformOffice)
def change_office(office_id: uuid.UUID, body: OfficeStateIn, owner: Owner = Depends(get_owner),
                  db: Session = Depends(get_platform_db)):
    office = db.scalar(select(Office).where(Office.id == office_id).with_for_update())
    if office is None:
        raise NOT_FOUND
    if body.status == OfficeStatus.trial and body.ends_on is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A trial needs its last day")
    before = {"status": office.status.value, "ends_on": office.ends_on and office.ends_on.isoformat()}
    office.status, office.ends_on = body.status, body.ends_on
    after = {"status": office.status.value, "ends_on": office.ends_on and office.ends_on.isoformat()}
    if after != before:
        write_log(db, owner.id, "office_changed", office.id, before=before, after=after)
    db.commit()
    return office_row(office, office_stats(db))


@router.get("/log", response_model=list[LogRow])
def get_log(limit: int = Query(default=100, ge=1, le=200), offset: int = Query(default=0, ge=0, le=1_000_000),
            _: Owner = Depends(get_owner), db: Session = Depends(get_platform_db)):
    return log_rows(db, None, limit, offset)
