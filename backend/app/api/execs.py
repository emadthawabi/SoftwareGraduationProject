import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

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
from app.api.matter_people import check_client, link_client, link_lawyer
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import Case
from app.models.client import Client
from app.models.execution import Exec, ExecDebtor, ExecDisbursement, ExecPayment
from app.models.matter import Matter, MatterStatus, MatterType
from app.models.shared import LawyerRole, MatterClient, MatterLawyer, TaskKind
from app.schemas.execs import (
    EXEC_FIELDS,
    MATTER_FIELDS,
    DebtorCreate,
    DebtorOut,
    DebtorUpdate,
    ExecCreate,
    ExecOut,
    ExecSummary,
    ExecUpdate,
)
from app.services import money_locks
from app.services.audit import audit_archive, audit_create, audit_update, snapshot
from app.services.execs import debtor_names, money, money_totals, remaining
from app.services.matter_summary import last_procedures, next_tasks
from app.services.matter_people import principal_clients, principal_lawyers

router = APIRouter(tags=["enforcement files"])

DUPLICATE_NO = "Internal number already used"
NOT_FOUND = "Enforcement file not found"


def load_exec(db: Session, auth: AuthContext, exec_id: uuid.UUID) -> tuple[Matter, Exec]:
    matter = get_or_404(db, auth, Matter, exec_id, NOT_FOUND)
    detail = db.get(Exec, exec_id)
    if matter.type != MatterType.enforcement or detail is None or detail.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return matter, detail


def computed_fields(db: Session, auth: AuthContext, rows: list[tuple[Matter, Exec]]) -> dict[uuid.UUID, dict]:
    ids = [matter.id for matter, _ in rows]
    totals = money_totals(db, auth.office_id, ids)
    parts = {
        "principal_client": principal_clients(db, auth.office_id, ids),
        "principal_lawyer": principal_lawyers(db, auth.office_id, ids),
        "next_request": next_tasks(db, auth.office_id, ids, TaskKind.request),
        "last_procedure": last_procedures(db, auth.office_id, ids),
    }
    debtors = debtor_names(db, auth.office_id, ids)
    result = {}
    for _, detail in rows:
        data = {name: values.get(detail.id) for name, values in parts.items()}
        data.update(totals[detail.id], debtors=debtors[detail.id],
                    remaining=remaining(detail.value, totals[detail.id]["collected"]))
        result[detail.id] = data
    return result


def exec_out(matter: Matter, detail: Exec, computed: dict[str, Any]) -> dict[str, Any]:
    data = {field: getattr(matter, field) for field in ExecOut.model_fields if hasattr(matter, field)}
    data.update({field: getattr(detail, field) for field in EXEC_FIELDS})
    data.update(computed)
    return data


def full_exec_out(db: Session, auth: AuthContext, matter: Matter, detail: Exec) -> dict[str, Any]:
    return exec_out(matter, detail, computed_fields(db, auth, [(matter, detail)])[detail.id])


def check_dates(matter: Matter) -> None:
    if matter.opened_on and matter.closed_on and matter.closed_on < matter.opened_on:
        raise unprocessable("closed_on cannot be before opened_on")


def check_original_case(db: Session, auth: AuthContext, case_id: uuid.UUID | None) -> None:
    if case_id is None:
        return
    found = db.scalar(select(Case.id).join(Matter, Matter.id == Case.id).where(
        Case.id == case_id, Matter.office_id == auth.office_id,
        Case.deleted_at.is_(None), Matter.deleted_at.is_(None)))
    if found is None:
        raise unprocessable("original_case_id must be a case of this office")


def default_title(db: Session, auth: AuthContext, body: ExecCreate) -> str:
    if body.client_id is not None and body.debtor_name:
        client = check_client(db, auth, body.client_id)
        return f"{client.name} ضد {body.debtor_name}"[:300]
    return body.exec_no


def search_condition(q: str) -> ColumnElement[bool]:
    match = matcher(q)
    return or_(
        match(Matter.title),
        match(Matter.internal_no),
        match(Exec.exec_no),
        match(Exec.original_case_no),
        match(Exec.department),
        select(ExecDebtor.id).where(ExecDebtor.exec_id == Matter.id, ExecDebtor.deleted_at.is_(None),
                                    match(ExecDebtor.name)).exists(),
        select(MatterClient.id).join(Client, Client.id == MatterClient.client_id)
        .where(MatterClient.matter_id == Matter.id, MatterClient.deleted_at.is_(None),
               Client.deleted_at.is_(None), match(Client.name)).exists(),
    )


def total_of(model: Any):
    return (select(func.coalesce(func.sum(model.amount), 0))
            .where(model.exec_id == Matter.id, model.deleted_at.is_(None))
            .scalar_subquery())


def visible_execs(auth: AuthContext):
    return (
        select(Matter, Exec)
        .join(Exec, Exec.id == Matter.id)
        .where(Matter.office_id == auth.office_id, Matter.type == MatterType.enforcement,
               Matter.deleted_at.is_(None), Exec.deleted_at.is_(None))
    )


@router.get("/execs", response_model=list[ExecOut])
def list_execs(
    page: Page = Depends(page_params),
    status_filter: MatterStatus | None = Query(default=None, alias="status"),
    archived: bool = False,
    lawyer_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
    pending_handover: bool = False,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = visible_execs(auth).where(
        Matter.archived_at.is_not(None) if archived else Matter.archived_at.is_(None))
    if page.q:
        query = query.where(search_condition(page.q))
    if status_filter is not None:
        query = query.where(Matter.status == status_filter)
    if lawyer_id is not None:
        query = query.where(select(MatterLawyer.id).where(
            MatterLawyer.matter_id == Matter.id, MatterLawyer.user_id == lawyer_id,
            MatterLawyer.deleted_at.is_(None)).exists())
    if client_id is not None:
        query = query.where(select(MatterClient.id).where(
            MatterClient.matter_id == Matter.id, MatterClient.client_id == client_id,
            MatterClient.deleted_at.is_(None)).exists())
    if pending_handover:
        query = query.where(total_of(ExecPayment) > total_of(ExecDisbursement))
    query = query.order_by(Matter.created_at.desc(), Matter.id).limit(page.limit).offset(page.offset)
    rows = [tuple(row) for row in db.execute(query).all()]
    computed = computed_fields(db, auth, rows)
    return [exec_out(matter, detail, computed[detail.id]) for matter, detail in rows]


@router.get("/execs/summary", response_model=ExecSummary)
def exec_summary(
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    files = visible_execs(auth).with_only_columns(Matter.id, Exec.value).subquery()
    value_total = db.scalar(select(func.coalesce(func.sum(files.c.value), 0)))

    def total(model: Any):
        return money(db.scalar(
            select(func.coalesce(func.sum(model.amount), 0))
            .where(model.office_id == auth.office_id, model.deleted_at.is_(None),
                   model.exec_id.in_(select(files.c.id)))))

    collected, handed = total(ExecPayment), total(ExecDisbursement)
    return {"value_total": money(value_total), "collected": collected,
            "handed_over": handed, "not_handed_over": collected - handed}


@router.post("/execs", response_model=ExecOut, status_code=status.HTTP_201_CREATED)
def create_exec(
    body: ExecCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    data = body.model_dump()
    ensure_unique(db, auth, Matter.internal_no, data["internal_no"], DUPLICATE_NO)
    check_original_case(db, auth, body.original_case_id)
    data["title"] = data["title"] or default_title(db, auth, body)
    stamp = {"office_id": auth.office_id, "created_by": auth.user_id, "updated_by": auth.user_id}
    matter = Matter(type=MatterType.enforcement, **stamp, **{k: data[k] for k in MATTER_FIELDS})
    check_dates(matter)
    db.add(matter)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE_NO)
    detail = Exec(id=matter.id, **stamp, **{k: data[k] for k in EXEC_FIELDS})
    db.add(detail)
    audit_create(db, auth, matter)
    audit_create(db, auth, detail)
    if body.client_id is not None:
        link_client(db, auth, matter.id, body.client_id, is_principal=True)
    if body.lawyer_id is not None:
        link_lawyer(db, auth, matter.id, body.lawyer_id, LawyerRole.principal)
    if body.debtor_name:
        debtor = ExecDebtor(id=uuid.uuid4(), exec_id=matter.id, name=body.debtor_name, **stamp)
        db.add(debtor)
        audit_create(db, auth, debtor)
    db.commit()
    db.refresh(matter)
    db.refresh(detail)
    return full_exec_out(db, auth, matter, detail)


@router.get("/execs/{exec_id}", response_model=ExecOut)
def get_exec(
    exec_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return full_exec_out(db, auth, *load_exec(db, auth, exec_id))


@router.patch("/execs/{exec_id}", response_model=ExecOut)
def update_exec(
    exec_id: uuid.UUID,
    body: ExecUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matter, detail = load_exec(db, auth, exec_id)
    changes = body.model_dump(exclude_unset=True)
    if "internal_no" in changes and changes["internal_no"] != matter.internal_no:
        ensure_unique(db, auth, Matter.internal_no, changes["internal_no"], DUPLICATE_NO, exclude_id=matter.id)
    if changes.get("original_case_id") is not None and changes["original_case_id"] != detail.original_case_id:
        check_original_case(db, auth, changes["original_case_id"])
    matter_before, detail_before = snapshot(matter), snapshot(detail)
    apply_changes(matter, {k: v for k, v in changes.items() if k in MATTER_FIELDS}, auth)
    apply_changes(detail, {k: v for k, v in changes.items() if k in EXEC_FIELDS}, auth)
    check_dates(matter)
    audit_update(db, auth, matter, matter_before)
    audit_update(db, auth, detail, detail_before)
    db.commit()
    db.refresh(matter)
    db.refresh(detail)
    return full_exec_out(db, auth, matter, detail)


@router.delete("/execs/{exec_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exec(
    exec_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    money_locks.lock_matters(db, auth, [exec_id])
    matter, detail = load_exec(db, auth, exec_id)
    money_locks.refuse_if_money(db, auth, matter.id)
    soft_delete(db, auth, detail)
    soft_delete(db, auth, matter)
    db.commit()


@router.post("/execs/{exec_id}/archive", response_model=ExecOut)
def archive_exec(
    exec_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matter, detail = load_exec(db, auth, exec_id)
    if matter.archived_at is None:
        before = snapshot(matter)
        matter.archived_at = utcnow()
        matter.updated_by = auth.user_id
        audit_archive(db, auth, matter, before)
        db.commit()
        db.refresh(matter)
    return full_exec_out(db, auth, matter, detail)


def load_debtor(db: Session, auth: AuthContext, debtor_id: uuid.UUID) -> ExecDebtor:
    debtor = get_or_404(db, auth, ExecDebtor, debtor_id, "Debtor not found")
    load_exec(db, auth, debtor.exec_id)
    return debtor


@router.get("/execs/{exec_id}/debtors", response_model=list[DebtorOut])
def list_debtors(
    exec_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_exec(db, auth, exec_id)
    return db.scalars(
        select(ExecDebtor)
        .where(ExecDebtor.exec_id == exec_id, ExecDebtor.office_id == auth.office_id,
               ExecDebtor.deleted_at.is_(None))
        .order_by(ExecDebtor.created_at, ExecDebtor.id)
    ).all()


@router.post("/execs/{exec_id}/debtors", response_model=DebtorOut, status_code=status.HTTP_201_CREATED)
def create_debtor(
    exec_id: uuid.UUID,
    body: DebtorCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_exec(db, auth, exec_id)
    debtor = ExecDebtor(id=uuid.uuid4(), exec_id=exec_id, office_id=auth.office_id,
                        created_by=auth.user_id, updated_by=auth.user_id, **body.model_dump())
    db.add(debtor)
    audit_create(db, auth, debtor)
    db.commit()
    db.refresh(debtor)
    return debtor


@router.get("/debtors/{debtor_id}", response_model=DebtorOut)
def get_debtor(
    debtor_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_debtor(db, auth, debtor_id)


@router.patch("/debtors/{debtor_id}", response_model=DebtorOut)
def update_debtor(
    debtor_id: uuid.UUID,
    body: DebtorUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    debtor = load_debtor(db, auth, debtor_id)
    before = snapshot(debtor)
    apply_changes(debtor, body.model_dump(exclude_unset=True), auth)
    audit_update(db, auth, debtor, before)
    db.commit()
    db.refresh(debtor)
    return debtor


@router.delete("/debtors/{debtor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_debtor(
    debtor_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_debtor(db, auth, debtor_id))
    db.commit()
