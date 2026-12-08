import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.common import (
    Page,
    apply_changes,
    ensure_unique,
    get_or_404,
    like,
    page_params,
    soft_delete,
    unprocessable,
    utcnow,
)
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import Case, CaseType, Stage
from app.models.matter import Matter, MatterStatus, MatterType
from app.schemas.case import CASE_FIELDS, MATTER_FIELDS, CaseCreate, CaseOut, CaseUpdate
from app.services.audit import audit_archive, audit_create, audit_update, snapshot
from app.services.stages import current_stages, next_sessions

router = APIRouter(prefix="/cases", tags=["cases"])

DUPLICATE_NO = "Internal number already used"


def case_out(matter: Matter, case: Case, stage: Stage | None = None,
             session: dict[str, Any] | None = None) -> dict[str, Any]:
    data = {field: getattr(matter, field) for field in CaseOut.model_fields if hasattr(matter, field)}
    data.update({field: getattr(case, field) for field in CASE_FIELDS})
    data["current_stage"] = stage
    data["next_session"] = session
    return data


def full_case_out(db: Session, auth: AuthContext, matter: Matter, case: Case) -> dict[str, Any]:
    return case_out(matter, case,
                    current_stages(db, auth.office_id, [case.id]).get(case.id),
                    next_sessions(db, auth.office_id, [case.id]).get(case.id))


def load_case(db: Session, auth: AuthContext, case_id: uuid.UUID) -> tuple[Matter, Case]:
    matter = get_or_404(db, auth, Matter, case_id, "Case not found")
    case = db.get(Case, case_id)
    if matter.type != MatterType.case or case is None or case.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    return matter, case


def check_dates(matter: Matter) -> None:
    if matter.opened_on and matter.closed_on and matter.closed_on < matter.opened_on:
        raise unprocessable("closed_on cannot be before opened_on")


@router.get("", response_model=list[CaseOut])
def list_cases(
    page: Page = Depends(page_params),
    status_filter: MatterStatus | None = Query(default=None, alias="status"),
    case_type: CaseType | None = None,
    archived: bool = False,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = (
        select(Matter, Case)
        .join(Case, Case.id == Matter.id)
        .where(
            Matter.office_id == auth.office_id,
            Matter.type == MatterType.case,
            Matter.deleted_at.is_(None),
            Case.deleted_at.is_(None),
            Matter.archived_at.is_not(None) if archived else Matter.archived_at.is_(None),
        )
    )
    if page.q:
        pattern = like(page.q)
        query = query.where(or_(Matter.title.ilike(pattern, escape="\\"),
                                Matter.internal_no.ilike(pattern, escape="\\")))
    if status_filter is not None:
        query = query.where(Matter.status == status_filter)
    if case_type is not None:
        query = query.where(Case.case_type == case_type)
    query = query.order_by(Matter.created_at.desc(), Matter.id).limit(page.limit).offset(page.offset)
    rows = db.execute(query).all()
    ids = [case.id for _, case in rows]
    stages = current_stages(db, auth.office_id, ids)
    sessions = next_sessions(db, auth.office_id, ids)
    return [case_out(matter, case, stages.get(case.id), sessions.get(case.id)) for matter, case in rows]


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(
    body: CaseCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    data = body.model_dump()
    ensure_unique(db, auth, Matter.internal_no, data["internal_no"], DUPLICATE_NO)
    stamp = {"office_id": auth.office_id, "created_by": auth.user_id, "updated_by": auth.user_id}
    matter = Matter(type=MatterType.case, **stamp, **{k: data[k] for k in MATTER_FIELDS})
    check_dates(matter)
    db.add(matter)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE_NO)
    case = Case(id=matter.id, **stamp, **{k: data[k] for k in CASE_FIELDS})
    db.add(case)
    audit_create(db, auth, matter)
    audit_create(db, auth, case)
    db.commit()
    db.refresh(matter)
    db.refresh(case)
    return full_case_out(db, auth, matter, case)


@router.get("/{case_id}", response_model=CaseOut)
def get_case(
    case_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return full_case_out(db, auth, *load_case(db, auth, case_id))


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(
    case_id: uuid.UUID,
    body: CaseUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matter, case = load_case(db, auth, case_id)
    changes = body.model_dump(exclude_unset=True)
    if "internal_no" in changes and changes["internal_no"] != matter.internal_no:
        ensure_unique(db, auth, Matter.internal_no, changes["internal_no"], DUPLICATE_NO, exclude_id=matter.id)
    matter_before, case_before = snapshot(matter), snapshot(case)
    apply_changes(matter, {k: v for k, v in changes.items() if k in MATTER_FIELDS}, auth)
    apply_changes(case, {k: v for k, v in changes.items() if k in CASE_FIELDS}, auth)
    check_dates(matter)
    audit_update(db, auth, matter, matter_before)
    audit_update(db, auth, case, case_before)
    db.commit()
    db.refresh(matter)
    db.refresh(case)
    return full_case_out(db, auth, matter, case)


@router.delete("/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_case(
    case_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matter, case = load_case(db, auth, case_id)
    soft_delete(db, auth, case)
    soft_delete(db, auth, matter)
    db.commit()


@router.post("/{case_id}/archive", response_model=CaseOut)
def archive_case(
    case_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matter, case = load_case(db, auth, case_id)
    if matter.archived_at is None:
        before = snapshot(matter)
        matter.archived_at = utcnow()
        matter.updated_by = auth.user_id
        audit_archive(db, auth, matter, before)
        db.commit()
        db.refresh(matter)
    return full_case_out(db, auth, matter, case)
