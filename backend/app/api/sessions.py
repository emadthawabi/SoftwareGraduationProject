import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.cases import load_case
from app.api.common import (
    Page,
    apply_changes,
    check_attachment,
    check_lawyer,
    get_or_404,
    page_params,
    soft_delete,
    unprocessable,
    utcnow,
)
from app.api.stages import load_stage
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import Case, CourtSession, Judgment, SessionStatus, Stage
from app.models.matter import Matter
from app.schemas.session import (
    CalendarRow,
    JudgmentCreate,
    JudgmentOut,
    JudgmentUpdate,
    SessionCreate,
    SessionOut,
    SessionUpdate,
    as_utc,
)
from app.services.audit import audit_create, audit_update, snapshot

router = APIRouter(tags=["sessions"])


class When(str, Enum):
    upcoming = "upcoming"
    past = "past"
    all = "all"


def load_session(db: Session, auth: AuthContext, session_id: uuid.UUID) -> CourtSession:
    session = get_or_404(db, auth, CourtSession, session_id, "Session not found")
    load_stage(db, auth, session.stage_id)
    return session


def load_judgment(db: Session, auth: AuthContext, judgment_id: uuid.UUID) -> Judgment:
    judgment = get_or_404(db, auth, Judgment, judgment_id, "Judgment not found")
    load_stage(db, auth, judgment.stage_id)
    return judgment


def check_session(db: Session, auth: AuthContext, session: CourtSession, changed: set[str]) -> None:
    for field in ("attending_lawyer_id", "substituting_for_id"):
        value = getattr(session, field)
        if field in changed and value is not None:
            check_lawyer(db, auth, value, field)
    if session.substituting_for_id is not None:
        if session.attending_lawyer_id is None:
            raise unprocessable("substituting_for_id needs an attending_lawyer_id")
        if session.substituting_for_id == session.attending_lawyer_id:
            raise unprocessable("A lawyer cannot substitute for themselves")
    if "previous_session_id" in changed and session.previous_session_id is not None:
        if session.previous_session_id == session.id:
            raise unprocessable("A session cannot follow itself")
        previous = db.scalar(select(CourtSession.id).where(
            CourtSession.id == session.previous_session_id,
            CourtSession.stage_id == session.stage_id,
            CourtSession.office_id == auth.office_id,
            CourtSession.deleted_at.is_(None),
        ))
        if previous is None:
            raise unprocessable("previous_session_id must be a session of the same stage")


def case_id_of(db: Session, stage_id: uuid.UUID) -> uuid.UUID:
    return db.scalar(select(Stage.case_id).where(Stage.id == stage_id))


def check_judgment(judgment: Judgment) -> None:
    if judgment.notified_on and judgment.issued_on and judgment.notified_on < judgment.issued_on:
        raise unprocessable("notified_on cannot be before issued_on")


def visible_sessions(auth: AuthContext):
    return (
        select(CourtSession, Stage, Matter)
        .join(Stage, Stage.id == CourtSession.stage_id)
        .join(Case, Case.id == Stage.case_id)
        .join(Matter, Matter.id == Case.id)
        .where(
            CourtSession.office_id == auth.office_id,
            CourtSession.deleted_at.is_(None),
            Stage.deleted_at.is_(None),
            Case.deleted_at.is_(None),
            Matter.deleted_at.is_(None),
        )
    )


def calendar_row(session: CourtSession, stage: Stage, matter: Matter) -> dict[str, Any]:
    data = SessionOut.model_validate(session).model_dump()
    data.update(case_id=matter.id, case_title=matter.title, internal_no=matter.internal_no,
                stage_level=stage.level, court=stage.court, case_no=stage.case_no)
    return data


@router.get("/sessions", response_model=list[CalendarRow])
def calendar(
    when: When = When.upcoming,
    date_from: datetime | None = Query(default=None, alias="from"),
    date_to: datetime | None = Query(default=None, alias="to"),
    status_filter: SessionStatus | None = Query(default=None, alias="status"),
    attending_lawyer_id: uuid.UUID | None = None,
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    for value in (date_from, date_to):
        if value is not None and value.tzinfo is None:
            raise unprocessable("from and to need a time zone")
    date_from, date_to = as_utc(date_from), as_utc(date_to)
    if date_from and date_to and date_to <= date_from:
        raise unprocessable("to must be after from")

    query = visible_sessions(auth)
    now = utcnow()
    if when == When.upcoming:
        query = query.where(CourtSession.scheduled_at >= now)
    elif when == When.past:
        query = query.where(CourtSession.scheduled_at < now)
    if date_from:
        query = query.where(CourtSession.scheduled_at >= date_from)
    if date_to:
        query = query.where(CourtSession.scheduled_at < date_to)
    if status_filter is not None:
        query = query.where(CourtSession.status == status_filter)
    if attending_lawyer_id is not None:
        query = query.where(CourtSession.attending_lawyer_id == attending_lawyer_id)

    order = CourtSession.scheduled_at.desc() if when == When.past else CourtSession.scheduled_at
    query = query.order_by(order, CourtSession.id).limit(page.limit).offset(page.offset)
    return [calendar_row(*row) for row in db.execute(query).all()]


@router.get("/cases/{case_id}/sessions", response_model=list[CalendarRow])
def list_case_sessions(
    case_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_case(db, auth, case_id)
    query = (visible_sessions(auth).where(Stage.case_id == case_id)
             .order_by(CourtSession.scheduled_at.desc(), CourtSession.id))
    return [calendar_row(*row) for row in db.execute(query).all()]


@router.get("/stages/{stage_id}/sessions", response_model=list[SessionOut])
def list_stage_sessions(
    stage_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_stage(db, auth, stage_id)
    return db.scalars(
        select(CourtSession)
        .where(CourtSession.stage_id == stage_id, CourtSession.office_id == auth.office_id,
               CourtSession.deleted_at.is_(None))
        .order_by(CourtSession.scheduled_at, CourtSession.id)
    ).all()


@router.post("/stages/{stage_id}/sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def create_session(
    stage_id: uuid.UUID,
    body: SessionCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_stage(db, auth, stage_id)
    data = body.model_dump()
    session = CourtSession(id=uuid.uuid4(), stage_id=stage_id, office_id=auth.office_id,
                           created_by=auth.user_id, updated_by=auth.user_id, **data)
    check_session(db, auth, session, {k for k, v in data.items() if v is not None})
    check_attachment(db, auth, session.minutes_attachment_id, case_id_of(db, stage_id), "minutes_attachment_id")
    db.add(session)
    audit_create(db, auth, session)
    db.commit()
    db.refresh(session)
    return session


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(
    session_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_session(db, auth, session_id)


@router.patch("/sessions/{session_id}", response_model=SessionOut)
def update_session(
    session_id: uuid.UUID,
    body: SessionUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    session = load_session(db, auth, session_id)
    before = snapshot(session)
    changes = body.model_dump(exclude_unset=True)
    # the checks query the database; without this SQLAlchemy would write the unchecked ids first (a 500)
    with db.no_autoflush:
        apply_changes(session, changes, auth)
        check_session(db, auth, session, set(changes))
        if "minutes_attachment_id" in changes:
            check_attachment(db, auth, session.minutes_attachment_id, case_id_of(db, session.stage_id),
                             "minutes_attachment_id")
    audit_update(db, auth, session, before)
    db.commit()
    db.refresh(session)
    return session


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_session(db, auth, session_id))
    db.commit()


@router.get("/stages/{stage_id}/judgments", response_model=list[JudgmentOut])
def list_judgments(
    stage_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_stage(db, auth, stage_id)
    return db.scalars(
        select(Judgment)
        .where(Judgment.stage_id == stage_id, Judgment.office_id == auth.office_id,
               Judgment.deleted_at.is_(None))
        .order_by(Judgment.issued_on, Judgment.created_at, Judgment.id)
    ).all()


@router.post("/stages/{stage_id}/judgments", response_model=JudgmentOut, status_code=status.HTTP_201_CREATED)
def create_judgment(
    stage_id: uuid.UUID,
    body: JudgmentCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_stage(db, auth, stage_id)
    judgment = Judgment(stage_id=stage_id, office_id=auth.office_id, created_by=auth.user_id,
                        updated_by=auth.user_id, **body.model_dump())
    check_judgment(judgment)
    check_attachment(db, auth, judgment.copy_attachment_id, case_id_of(db, stage_id), "copy_attachment_id")
    db.add(judgment)
    audit_create(db, auth, judgment)
    db.commit()
    db.refresh(judgment)
    return judgment


@router.get("/judgments/{judgment_id}", response_model=JudgmentOut)
def get_judgment(
    judgment_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_judgment(db, auth, judgment_id)


@router.patch("/judgments/{judgment_id}", response_model=JudgmentOut)
def update_judgment(
    judgment_id: uuid.UUID,
    body: JudgmentUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    judgment = load_judgment(db, auth, judgment_id)
    before = snapshot(judgment)
    changes = body.model_dump(exclude_unset=True)
    # the checks query the database; without this SQLAlchemy would write the unchecked ids first (a 500)
    with db.no_autoflush:
        apply_changes(judgment, changes, auth)
        check_judgment(judgment)
        if "copy_attachment_id" in changes:
            check_attachment(db, auth, judgment.copy_attachment_id, case_id_of(db, judgment.stage_id),
                             "copy_attachment_id")
    audit_update(db, auth, judgment, before)
    db.commit()
    db.refresh(judgment)
    return judgment


@router.delete("/judgments/{judgment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_judgment(
    judgment_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_judgment(db, auth, judgment_id))
    db.commit()
