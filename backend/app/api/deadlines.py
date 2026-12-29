import uuid
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import (
    Page,
    apply_changes,
    get_or_404,
    load_matter,
    office_today,
    page_params,
    soft_delete,
    unprocessable,
)
from app.api.sessions import When
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import Deadline, DeadlineStatus, Judgment, Stage
from app.models.matter import Matter
from app.schemas.deadline import DeadlineCreate, DeadlineOut, DeadlineRow, DeadlineUpdate, DeadlineVerify
from app.services.audit import audit_create, audit_update, snapshot

router = APIRouter(tags=["deadlines"])

CALCULATION_INPUTS = {"starts_on", "duration_days"}
due_on = func.coalesce(Deadline.approved_on, Deadline.calculated_on)


def load_deadline(db: Session, auth: AuthContext, deadline_id: uuid.UUID) -> Deadline:
    deadline = get_or_404(db, auth, Deadline, deadline_id, "Deadline not found")
    load_matter(db, auth, deadline.matter_id)
    return deadline


def calculate(starts_on: date | None, duration_days: int | None) -> date | None:
    if starts_on is None or duration_days is None:
        return None
    return starts_on + timedelta(days=duration_days)


def check_judgment(db: Session, auth: AuthContext, deadline: Deadline) -> None:
    if deadline.judgment_id is None:
        return
    found = db.scalar(
        select(Judgment.id)
        .join(Stage, Stage.id == Judgment.stage_id)
        .where(
            Judgment.id == deadline.judgment_id,
            Judgment.office_id == auth.office_id,
            Judgment.deleted_at.is_(None),
            Stage.deleted_at.is_(None),
            Stage.case_id == deadline.matter_id,
        )
    )
    if found is None:
        raise unprocessable("judgment_id must be a judgment of this case")


def deadline_row(deadline: Deadline, matter: Matter) -> dict[str, Any]:
    data = DeadlineOut.model_validate(deadline).model_dump()
    data.update(matter_title=matter.title, internal_no=matter.internal_no)
    return data


@router.get("/deadlines", response_model=list[DeadlineRow])
def list_office_deadlines(
    when: When = When.upcoming,
    status_filter: DeadlineStatus | None = Query(default=None, alias="status"),
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = (
        select(Deadline, Matter)
        .join(Matter, Matter.id == Deadline.matter_id)
        .where(Deadline.office_id == auth.office_id, Deadline.deleted_at.is_(None), Matter.deleted_at.is_(None))
    )
    today = office_today()
    if when == When.upcoming:
        query = query.where(due_on >= today, Deadline.status != DeadlineStatus.closed)
        query = query.order_by(due_on, Deadline.id)
    elif when == When.past:
        query = query.where(due_on < today).order_by(due_on.desc(), Deadline.id)
    else:
        query = query.order_by(due_on.is_(None), due_on, Deadline.id)
    if status_filter is not None:
        query = query.where(Deadline.status == status_filter)
    query = query.limit(page.limit).offset(page.offset)
    return [deadline_row(*row) for row in db.execute(query).all()]


@router.get("/matters/{matter_id}/deadlines", response_model=list[DeadlineOut])
def list_deadlines(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    return db.scalars(
        select(Deadline)
        .where(Deadline.matter_id == matter_id, Deadline.office_id == auth.office_id,
               Deadline.deleted_at.is_(None))
        .order_by(due_on.is_(None), due_on, Deadline.created_at, Deadline.id)
    ).all()


@router.post("/matters/{matter_id}/deadlines", response_model=DeadlineOut, status_code=status.HTTP_201_CREATED)
def create_deadline(
    matter_id: uuid.UUID,
    body: DeadlineCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    deadline = Deadline(matter_id=matter_id, office_id=auth.office_id, created_by=auth.user_id,
                        updated_by=auth.user_id, status=DeadlineStatus.calculated, **body.model_dump())
    deadline.calculated_on = calculate(deadline.starts_on, deadline.duration_days)
    check_judgment(db, auth, deadline)
    db.add(deadline)
    audit_create(db, auth, deadline)
    db.commit()
    db.refresh(deadline)
    return deadline


@router.get("/deadlines/{deadline_id}", response_model=DeadlineOut)
def get_deadline(
    deadline_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_deadline(db, auth, deadline_id)


@router.patch("/deadlines/{deadline_id}", response_model=DeadlineOut)
def update_deadline(
    deadline_id: uuid.UUID,
    body: DeadlineUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    deadline = load_deadline(db, auth, deadline_id)
    changes = body.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] not in (DeadlineStatus.closed, deadline.status):
        raise unprocessable("status can only be set to closed; use verify to approve a date")
    before = snapshot(deadline)
    inputs_changed = any(k in changes and changes[k] != getattr(deadline, k) for k in CALCULATION_INPUTS)
    # the checks query the database; without this SQLAlchemy would write the unchecked ids first (a 500)
    with db.no_autoflush:
        apply_changes(deadline, changes, auth)
        if inputs_changed:
            deadline.calculated_on = calculate(deadline.starts_on, deadline.duration_days)
            deadline.approved_on = None
            deadline.verified_by_id = None
            deadline.change_reason = None
            if deadline.status == DeadlineStatus.verified:
                deadline.status = DeadlineStatus.calculated
        if "judgment_id" in changes:
            check_judgment(db, auth, deadline)
    audit_update(db, auth, deadline, before)
    db.commit()
    db.refresh(deadline)
    return deadline


@router.post("/deadlines/{deadline_id}/verify", response_model=DeadlineOut)
def verify_deadline(
    deadline_id: uuid.UUID,
    body: DeadlineVerify,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    deadline = load_deadline(db, auth, deadline_id)
    if deadline.status == DeadlineStatus.closed:
        raise unprocessable("A closed deadline cannot be verified")
    if body.approved_on != deadline.calculated_on and not body.change_reason:
        raise unprocessable("change_reason is required when the approved date differs from the calculated date")
    before = snapshot(deadline)
    apply_changes(deadline, {
        "approved_on": body.approved_on,
        "change_reason": body.change_reason,
        "verified_by_id": auth.user_id,
        "status": DeadlineStatus.verified,
    }, auth)
    audit_update(db, auth, deadline, before)
    db.commit()
    db.refresh(deadline)
    return deadline


@router.delete("/deadlines/{deadline_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_deadline(
    deadline_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_deadline(db, auth, deadline_id))
    db.commit()
