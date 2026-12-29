"""سجل التعديلات: reading the append-only audit log. Nothing here writes to it."""
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import Page, load_matter, page_params, unprocessable
from app.core.config import settings
from app.core.security import AuthContext, require_admin, require_password_changed
from app.db.session import get_db
from app.models.audit import AuditAction, AuditLog
from app.models.case import CaseOpponent, CourtSession, Deadline, Judgment, Stage
from app.models.execution import ExecDebtor, ExecDisbursement, ExecPayment
from app.models.finance import FeeInstallment, Invoice, InvoiceLine
from app.models.office import User
from app.models.shared import Attachment, Expense, MatterClient, MatterLawyer, Procedure, RequiredItem, Task
from app.schemas.audit import TABLE_LABELS, AuditRow
from app.schemas.common import Day

router = APIRouter(tags=["audit"])

# Children found by matter_id / case_id / exec_id, and grandchildren found through them.
BY_MATTER = (MatterClient, MatterLawyer, Task, Procedure, RequiredItem, Expense, Attachment, Deadline,
             FeeInstallment, Invoice)
BY_CASE = (Stage, CaseOpponent)
BY_EXEC = (ExecDebtor, ExecPayment, ExecDisbursement)


def office_day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=ZoneInfo(settings.office_timezone))


def rows_out(db: Session, query) -> list[dict[str, Any]]:
    rows = db.execute(
        query.add_columns(User.name).outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.at.desc(), AuditLog.id)
    ).all()
    result = []
    for log, user_name in rows:
        data = AuditRow.model_validate(log).model_dump()
        data.update(user_name=user_name, table_label=TABLE_LABELS.get(log.table_name))
        result.append(data)
    return result


@router.get("/audit", response_model=list[AuditRow])
def audit_log(
    user_id: uuid.UUID | None = None,
    action: AuditAction | None = None,
    table: str | None = Query(default=None, description="A table name, such as invoices"),
    record_id: uuid.UUID | None = None,
    date_from: Day | None = Query(default=None, alias="from", description="Office-local date"),
    date_to: Day | None = Query(default=None, alias="to", description="Office-local date, included"),
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """The whole office's log: admins only (it includes logins and user management)."""
    if table is not None and table not in TABLE_LABELS:
        raise unprocessable("Unknown table")
    if date_from and date_to and date_to < date_from:
        raise unprocessable("to cannot be before from")
    query = select(AuditLog).where(AuditLog.office_id == auth.office_id)
    if user_id is not None:
        query = query.where(AuditLog.user_id == user_id)
    if action is not None:
        query = query.where(AuditLog.action == action)
    if table is not None:
        query = query.where(AuditLog.table_name == table)
    if record_id is not None:
        query = query.where(AuditLog.record_id == record_id)
    if date_from is not None:
        query = query.where(AuditLog.at >= office_day_start(date_from))
    if date_to is not None:
        query = query.where(AuditLog.at < office_day_start(date_to + timedelta(days=1)))
    return rows_out(db, query.limit(page.limit).offset(page.offset))


def file_record_ids(db: Session, auth: AuthContext, matter_id: uuid.UUID) -> set[uuid.UUID]:
    """Every record that belongs to the file, deleted ones too. The file's detail rows
    (cases, execs, ofiles, comp_details, land_details) share its id."""
    ids = {matter_id}

    def collect(model: Any, column: Any, values: Any) -> list[uuid.UUID]:
        found = list(db.scalars(select(model.id).where(model.office_id == auth.office_id, column.in_(values))))
        ids.update(found)
        return found

    found = {model: collect(model, model.matter_id, [matter_id]) for model in BY_MATTER}
    for model in BY_CASE:
        found[model] = collect(model, model.case_id, [matter_id])
    for model in BY_EXEC:
        collect(model, model.exec_id, [matter_id])
    if found[Invoice]:
        collect(InvoiceLine, InvoiceLine.invoice_id, found[Invoice])
    if found[Stage]:
        collect(CourtSession, CourtSession.stage_id, found[Stage])
        collect(Judgment, Judgment.stage_id, found[Stage])
    return ids


@router.get("/matters/{matter_id}/history", response_model=list[AuditRow])
def file_history(
    matter_id: uuid.UUID,
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    """Everything that happened on one file, newest first. Open to every user of the office."""
    load_matter(db, auth, matter_id)
    ids = file_record_ids(db, auth, matter_id)
    query = select(AuditLog).where(AuditLog.office_id == auth.office_id, AuditLog.record_id.in_(ids))
    return rows_out(db, query.limit(page.limit).offset(page.offset))
