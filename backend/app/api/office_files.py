import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.api.common import (
    Page,
    apply_changes,
    ensure_unique,
    get_or_404,
    matcher,
    office_today,
    page_params,
    soft_delete,
    unprocessable,
    utcnow,
)
from app.api.matter_people import link_client, link_lawyer
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.client import Client
from app.models.matter import Matter, MatterStatus, MatterType
from app.models.office_file import CompanyDetails, LandDetails, OfficeFile, OfficeFileKind
from app.models.shared import LawyerRole, MatterClient, MatterLawyer, Task, TaskKind
from app.schemas.office_files import (
    COMPANY_FIELDS,
    LAND_FIELDS,
    MATTER_FIELDS,
    OFILE_FIELDS,
    OfficeFileCreate,
    OfficeFileOut,
    OfficeFileUpdate,
)
from app.services import money_locks
from app.services.audit import audit_archive, audit_create, audit_update, snapshot
from app.services.finance import fee_paid_by_matter
from app.services.matter_people import principal_clients, principal_lawyers
from app.services.matter_summary import next_tasks, paid_fee_totals, required_counts, task_counts

router = APIRouter(prefix="/office-files", tags=["office files"])

DUPLICATE_NO = "Internal number already used"
NOT_FOUND = "Office file not found"
DETAIL_MODELS = {OfficeFileKind.company: CompanyDetails, OfficeFileKind.land: LandDetails}

Row = tuple[Matter, OfficeFile, CompanyDetails | None, LandDetails | None]


def visible_files(auth: AuthContext):
    return (
        select(Matter, OfficeFile, CompanyDetails, LandDetails)
        .join(OfficeFile, OfficeFile.id == Matter.id)
        .outerjoin(CompanyDetails, (CompanyDetails.id == OfficeFile.id) & CompanyDetails.deleted_at.is_(None))
        .outerjoin(LandDetails, (LandDetails.id == OfficeFile.id) & LandDetails.deleted_at.is_(None))
        .where(Matter.office_id == auth.office_id, Matter.type == MatterType.office,
               Matter.deleted_at.is_(None), OfficeFile.deleted_at.is_(None))
    )


def load_file(db: Session, auth: AuthContext, file_id: uuid.UUID) -> Row:
    query = visible_files(auth).where(Matter.id == file_id).execution_options(populate_existing=True)
    row = db.execute(query).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return tuple(row)


def computed_fields(db: Session, auth: AuthContext, ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    today = office_today()
    clients = principal_clients(db, auth.office_id, ids)
    lawyers = principal_lawyers(db, auth.office_id, ids)
    actions = next_tasks(db, auth.office_id, ids, TaskKind.upcoming_procedure)
    tasks = task_counts(db, auth.office_id, ids, today)
    papers = required_counts(db, auth.office_id, ids)
    fees = paid_fee_totals(db, auth.office_id, ids)
    paid = fee_paid_by_matter(db, auth.office_id, ids)
    return {i: {"principal_client": clients.get(i), "principal_lawyer": lawyers.get(i),
                "next_action": actions.get(i), "paid_fees": fees[i], "fee_paid": paid[i],
                **tasks[i], **papers[i]} for i in ids}


def file_out(row: Row, computed: dict[str, Any]) -> dict[str, Any]:
    matter, ofile, company, land = row
    data = {field: getattr(matter, field) for field in OfficeFileOut.model_fields if hasattr(matter, field)}
    data.update(kind=ofile.kind, classification=ofile.classification, company=company, land=land)
    data.update(computed)
    return data


def full_file_out(db: Session, auth: AuthContext, file_id: uuid.UUID) -> dict[str, Any]:
    return file_out(load_file(db, auth, file_id), computed_fields(db, auth, [file_id])[file_id])


def check_matter(matter: Matter) -> None:
    if matter.status == MatterStatus.on_hold:
        raise unprocessable("Office files are only open or closed")
    if matter.opened_on and matter.closed_on and matter.closed_on < matter.opened_on:
        raise unprocessable("closed_on cannot be before opened_on")


def check_blocks(kind: OfficeFileKind, company: Any, land: Any) -> None:
    if company is not None and kind != OfficeFileKind.company:
        raise unprocessable("company details are only for company files")
    if land is not None and kind != OfficeFileKind.land:
        raise unprocessable("land details are only for land files")


def search_condition(q: str) -> ColumnElement[bool]:
    match = matcher(q)
    return or_(
        match(Matter.title), match(Matter.internal_no), match(OfficeFile.classification),
        match(CompanyDetails.company_name), match(CompanyDetails.registration_no),
        match(LandDetails.parcel_no), match(LandDetails.basin_no), match(LandDetails.area_name),
        select(MatterClient.id).join(Client, Client.id == MatterClient.client_id)
        .where(MatterClient.matter_id == Matter.id, MatterClient.deleted_at.is_(None),
               Client.deleted_at.is_(None), match(Client.name)).exists(),
    )


@router.get("", response_model=list[OfficeFileOut])
def list_files(
    page: Page = Depends(page_params),
    kind: OfficeFileKind | None = None,
    status_filter: MatterStatus | None = Query(default=None, alias="status"),
    archived: bool = False,
    lawyer_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = visible_files(auth).where(
        Matter.archived_at.is_not(None) if archived else Matter.archived_at.is_(None))
    if page.q:
        query = query.where(search_condition(page.q))
    if kind is not None:
        query = query.where(OfficeFile.kind == kind)
    if status_filter is not None:
        query = query.where(Matter.status == status_filter)
    if lawyer_id is not None:
        query = query.where(or_(
            select(MatterLawyer.id).where(MatterLawyer.matter_id == Matter.id, MatterLawyer.user_id == lawyer_id,
                                          MatterLawyer.deleted_at.is_(None)).exists(),
            select(Task.id).where(Task.matter_id == Matter.id, Task.assignee_id == lawyer_id,
                                  Task.deleted_at.is_(None)).exists(),
        ))
    if client_id is not None:
        query = query.where(select(MatterClient.id).where(
            MatterClient.matter_id == Matter.id, MatterClient.client_id == client_id,
            MatterClient.deleted_at.is_(None)).exists())
    query = query.order_by(Matter.created_at.desc(), Matter.id).limit(page.limit).offset(page.offset)
    rows = [tuple(row) for row in db.execute(query).all()]
    computed = computed_fields(db, auth, [row[0].id for row in rows])
    return [file_out(row, computed[row[0].id]) for row in rows]


@router.post("", response_model=OfficeFileOut, status_code=status.HTTP_201_CREATED)
def create_file(
    body: OfficeFileCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    check_blocks(body.kind, body.company, body.land)
    data = body.model_dump()
    data["opened_on"] = data["opened_on"] or office_today()
    ensure_unique(db, auth, Matter.internal_no, data["internal_no"], DUPLICATE_NO)
    stamp = {"office_id": auth.office_id, "created_by": auth.user_id, "updated_by": auth.user_id}
    matter = Matter(type=MatterType.office, **stamp, **{k: data[k] for k in MATTER_FIELDS})
    check_matter(matter)
    db.add(matter)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE_NO)
    ofile = OfficeFile(id=matter.id, kind=body.kind, classification=data["classification"], **stamp)
    db.add(ofile)
    db.flush()
    audit_create(db, auth, matter)
    audit_create(db, auth, ofile)
    if body.kind == OfficeFileKind.company:
        values = {k: v for k, v in (data["company"] or {}).items() if v is not None}
        values.setdefault("company_name", data["title"][:200])
        detail = CompanyDetails(id=matter.id, **stamp, **values)
    elif body.kind == OfficeFileKind.land:
        detail = LandDetails(id=matter.id, **stamp, **(data["land"] or {}))
    else:
        detail = None
    if detail is not None:
        db.add(detail)
        audit_create(db, auth, detail)
    if body.client_id is not None:
        link_client(db, auth, matter.id, body.client_id, is_principal=True)
    if body.lawyer_id is not None:
        link_lawyer(db, auth, matter.id, body.lawyer_id, LawyerRole.principal)
    db.commit()
    return full_file_out(db, auth, matter.id)


@router.get("/{file_id}", response_model=OfficeFileOut)
def get_file(
    file_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return full_file_out(db, auth, file_id)


@router.patch("/{file_id}", response_model=OfficeFileOut)
def update_file(
    file_id: uuid.UUID,
    body: OfficeFileUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matter, ofile, company, land = load_file(db, auth, file_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("kind") not in (None, ofile.kind):
        raise unprocessable("The kind of an office file cannot be changed")
    check_blocks(ofile.kind, body.company, body.land)
    if "internal_no" in changes and changes["internal_no"] != matter.internal_no:
        ensure_unique(db, auth, Matter.internal_no, changes["internal_no"], DUPLICATE_NO, exclude_id=matter.id)
    updates = [
        (matter, {k: v for k, v in changes.items() if k in MATTER_FIELDS}),
        (ofile, {k: v for k, v in changes.items() if k in OFILE_FIELDS}),
    ]
    if body.company is not None:
        updates.append((company, {k: v for k, v in body.company.model_dump(exclude_unset=True).items()
                                  if k in COMPANY_FIELDS}))
    if body.land is not None:
        updates.append((land, {k: v for k, v in body.land.model_dump(exclude_unset=True).items()
                               if k in LAND_FIELDS}))
    for obj, values in updates:
        before = snapshot(obj)
        apply_changes(obj, values, auth)
        audit_update(db, auth, obj, before)
    check_matter(matter)
    db.commit()
    return full_file_out(db, auth, file_id)


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(
    file_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    money_locks.lock_matters(db, auth, [file_id])
    matter, ofile, company, land = load_file(db, auth, file_id)
    money_locks.refuse_if_money(db, auth, matter.id)
    for obj in (company, land, ofile, matter):
        if obj is not None:
            soft_delete(db, auth, obj)
    db.commit()


@router.post("/{file_id}/archive", response_model=OfficeFileOut)
def archive_file(
    file_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matter = load_file(db, auth, file_id)[0]
    if matter.archived_at is None:
        before = snapshot(matter)
        matter.archived_at = utcnow()
        matter.updated_by = auth.user_id
        audit_archive(db, auth, matter, before)
        db.commit()
    return full_file_out(db, auth, file_id)
