import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.common import (
    Page,
    apply_changes,
    ensure_unique,
    get_or_404,
    matcher,
    page_params,
    soft_delete,
    unprocessable,
    utcnow,
)
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.api.matter_people import link_client, link_lawyer
from app.models.case import Case, CaseOpponent, CaseType, Stage, StageLevel
from app.models.client import Client
from app.models.matter import Matter, MatterStatus, MatterType
from app.models.shared import LawyerRole, MatterClient, MatterLawyer
from app.schemas.case import CASE_FIELDS, MATTER_FIELDS, CaseCreate, CaseOut, CaseUpdate
from app.services import money_locks
from app.services.audit import audit_archive, audit_create, audit_update, snapshot
from app.services.matter_people import principal_clients, principal_lawyers
from app.services.stages import current_stage_level, current_stages, next_sessions, opponent_names

router = APIRouter(prefix="/cases", tags=["cases"])

DUPLICATE_NO = "Internal number already used"


def computed_fields(db: Session, auth: AuthContext, ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    parts = {
        "current_stage": current_stages(db, auth.office_id, ids),
        "next_session": next_sessions(db, auth.office_id, ids),
        "principal_client": principal_clients(db, auth.office_id, ids),
        "principal_lawyer": principal_lawyers(db, auth.office_id, ids),
        "opponents": opponent_names(db, auth.office_id, ids),
    }
    return {i: {name: values.get(i) for name, values in parts.items()} for i in ids}


def case_out(matter: Matter, case: Case, computed: dict[str, Any]) -> dict[str, Any]:
    data = {field: getattr(matter, field) for field in CaseOut.model_fields if hasattr(matter, field)}
    data.update({field: getattr(case, field) for field in CASE_FIELDS})
    data.update(computed)
    return data


def full_case_out(db: Session, auth: AuthContext, matter: Matter, case: Case) -> dict[str, Any]:
    return case_out(matter, case, computed_fields(db, auth, [case.id])[case.id])


def search_condition(q: str) -> ColumnElement[bool]:
    match = matcher(q)
    return or_(
        match(Matter.title),
        match(Matter.internal_no),
        select(CaseOpponent.id).where(CaseOpponent.case_id == Matter.id, CaseOpponent.deleted_at.is_(None),
                                      match(CaseOpponent.name)).exists(),
        select(Stage.id).where(Stage.case_id == Matter.id, Stage.deleted_at.is_(None),
                               match(Stage.case_no)).exists(),
        select(MatterClient.id).join(Client, Client.id == MatterClient.client_id)
        .where(MatterClient.matter_id == Matter.id, MatterClient.deleted_at.is_(None),
               Client.deleted_at.is_(None), match(Client.name)).exists(),
    )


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
    stage: StageLevel | None = None,
    archived: bool = False,
    lawyer_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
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
        query = query.where(search_condition(page.q))
    if lawyer_id is not None:
        query = query.where(select(MatterLawyer.id).where(
            MatterLawyer.matter_id == Matter.id, MatterLawyer.user_id == lawyer_id,
            MatterLawyer.deleted_at.is_(None)).exists())
    if client_id is not None:
        query = query.where(select(MatterClient.id).where(
            MatterClient.matter_id == Matter.id, MatterClient.client_id == client_id,
            MatterClient.deleted_at.is_(None)).exists())
    if status_filter is not None:
        query = query.where(Matter.status == status_filter)
    if stage is not None:
        query = query.where(current_stage_level() == stage)
    if case_type is not None:
        query = query.where(Case.case_type == case_type)
    query = query.order_by(Matter.created_at.desc(), Matter.id).limit(page.limit).offset(page.offset)
    rows = db.execute(query).all()
    computed = computed_fields(db, auth, [case.id for _, case in rows])
    return [case_out(matter, case, computed[case.id]) for matter, case in rows]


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
    if body.client_id is not None:
        link_client(db, auth, matter.id, body.client_id, is_principal=True)
    if body.lawyer_id is not None:
        link_lawyer(db, auth, matter.id, body.lawyer_id, LawyerRole.principal)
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
    money_locks.lock_matters(db, auth, [case_id])
    matter, case = load_case(db, auth, case_id)
    money_locks.refuse_if_money(db, auth, matter.id)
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
