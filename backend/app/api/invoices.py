import re
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.common import (
    Page,
    apply_changes,
    ensure_unique,
    get_or_404,
    matcher,
    load_matter,
    office_today,
    page_params,
    soft_delete,
    utcnow,
)
from app.api.matter_people import check_file_client, default_client
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.client import Client
from app.models.finance import FeeInstallment, Invoice, InvoiceLine, InvoiceStatus
from app.models.matter import Matter
from app.schemas.finance import (
    InvoiceCreate,
    InvoiceLineIn,
    InvoiceLineOut,
    InvoiceLineUpdate,
    InvoiceOut,
    InvoiceSummary,
    InvoiceUpdate,
    IssueIn,
    PaymentStatus,
)
from app.services import money_locks
from app.services.audit import audit_create, audit_update, snapshot
from app.services.execs import ZERO, money
from app.services.finance import (
    invoice_paid_expr,
    invoice_total_expr,
    line_paid,
    payment_status,
)

router = APIRouter(tags=["invoices"])

NOT_FOUND = money_locks.INVOICE_NOT_FOUND
DUPLICATE = "Invoice number already used"
LINE_NOT_FOUND = "Invoice line not found"
# Longer running numbers are ignored: one typed "2026/999999999..." would overflow the column for all.
NUMBER = re.compile(r"^(\d{4})/(\d{1,6})$")
NUMBER_TRIES = 3  # two requests can pick the same automatic number


def conflict(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail)


def visible_invoices(auth: AuthContext):
    return (
        select(Invoice, Matter, Client.name)
        .join(Matter, Matter.id == Invoice.matter_id)
        .join(Client, Client.id == Invoice.client_id)
        .where(Invoice.office_id == auth.office_id, Invoice.deleted_at.is_(None), Matter.deleted_at.is_(None))
    )


def load_invoice(db: Session, auth: AuthContext, invoice_id: uuid.UUID) -> Invoice:
    row = db.execute(visible_invoices(auth).where(Invoice.id == invoice_id)).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return row[0]


def require_draft(invoice: Invoice, action: str) -> None:
    if invoice.status != InvoiceStatus.draft:
        raise conflict(f"Only a draft invoice can {action}")


def next_number(db: Session, auth: AuthContext) -> str:
    """The next free number of this year, like 2026/0001. Deleted invoices keep their numbers."""
    year = office_today().year
    used = db.scalars(select(Invoice.number).where(
        Invoice.office_id == auth.office_id, Invoice.number.like(f"{year}/%")))
    used = set(used)
    highest = max((int(m.group(2)) for n in used if (m := NUMBER.match(n))), default=0)
    number = highest + 1
    while f"{year}/{number:04d}" in used:  # only after 999999
        number += 1
    return f"{year}/{number:04d}"


def lines_of(db: Session, auth: AuthContext, invoice_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict]]:
    result: dict[uuid.UUID, list[dict]] = {i: [] for i in invoice_ids}
    if not invoice_ids:
        return result
    lines = db.scalars(
        select(InvoiceLine)
        .where(InvoiceLine.office_id == auth.office_id, InvoiceLine.invoice_id.in_(invoice_ids),
               InvoiceLine.deleted_at.is_(None))
        .order_by(InvoiceLine.created_at, InvoiceLine.id)
    ).all()
    paid = line_paid(db, auth.office_id, [line.id for line in lines])
    for line in lines:
        data = InvoiceLineOut.model_validate(line).model_dump()
        data["paid"] = paid[line.id]
        result[line.invoice_id].append(data)
    return result


def invoice_out(invoice: Invoice, matter: Matter, client_name: str, lines: list[dict]) -> dict[str, Any]:
    data = {field: getattr(invoice, field) for field in InvoiceOut.model_fields if hasattr(invoice, field)}
    total = money(sum((line["amount"] for line in lines), ZERO))
    paid = money(sum((line["paid"] for line in lines), ZERO))
    data.update(matter_type=matter.type, matter_title=matter.title, internal_no=matter.internal_no,
                client_name=client_name, lines=lines, total=total, paid=paid,
                remaining=max(ZERO, total - paid), payment_status=payment_status(total, paid))
    return data


def full_invoice_out(db: Session, auth: AuthContext, invoice_id: uuid.UUID) -> dict[str, Any]:
    query = visible_invoices(auth).where(Invoice.id == invoice_id).execution_options(populate_existing=True)
    invoice, matter, client_name = db.execute(query).one()
    return invoice_out(invoice, matter, client_name, lines_of(db, auth, [invoice.id])[invoice.id])


def add_line(db: Session, auth: AuthContext, invoice: Invoice, body: InvoiceLineIn) -> InvoiceLine:
    # Lines keep the order they were added in; one transaction shares one now(), so stamp each line.
    line = InvoiceLine(id=uuid.uuid4(), invoice_id=invoice.id, office_id=auth.office_id, created_at=utcnow(),
                       created_by=auth.user_id, updated_by=auth.user_id, **body.model_dump())
    db.add(line)
    audit_create(db, auth, line)
    return line


def untie_installments(db: Session, auth: AuthContext, line_ids: list[uuid.UUID]) -> None:
    """An instalment tied to a removed line goes back to being paid on its own."""
    if not line_ids:
        return
    for installment in db.scalars(select(FeeInstallment).where(
            FeeInstallment.office_id == auth.office_id, FeeInstallment.invoice_line_id.in_(line_ids))):
        before = snapshot(installment)
        apply_changes(installment, {"invoice_line_id": None}, auth)
        audit_update(db, auth, installment, before)


@router.get("/invoices", response_model=list[InvoiceOut])
def list_invoices(
    status_filter: InvoiceStatus | None = Query(default=None, alias="status"),
    payment: PaymentStatus | None = Query(default=None, alias="payment_status"),
    client_id: uuid.UUID | None = None,
    matter_id: uuid.UUID | None = None,
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = visible_invoices(auth)
    if status_filter is not None:
        query = query.where(Invoice.status == status_filter)
    if payment is not None:
        total, paid = invoice_total_expr(), invoice_paid_expr()
        query = query.where({
            PaymentStatus.unpaid: paid <= 0,
            PaymentStatus.partial: and_(paid > 0, paid < total),
            PaymentStatus.paid: and_(paid > 0, paid >= total),
        }[payment])
    if client_id is not None:
        query = query.where(Invoice.client_id == client_id)
    if matter_id is not None:
        query = query.where(Invoice.matter_id == matter_id)
    if date_from is not None:
        query = query.where(Invoice.issued_on >= date_from)
    if date_to is not None:
        query = query.where(Invoice.issued_on <= date_to)
    if page.q:
        query = query.where(matcher(page.q)(Invoice.number))
    query = query.order_by(Invoice.created_at.desc(), Invoice.id).limit(page.limit).offset(page.offset)
    rows = db.execute(query).all()
    lines = lines_of(db, auth, [invoice.id for invoice, _, _ in rows])
    return [invoice_out(invoice, matter, name, lines[invoice.id]) for invoice, matter, name in rows]


@router.get("/invoices/summary", response_model=InvoiceSummary)
def invoice_summary(
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    """Issued invoices only: drafts and cancelled invoices are not owed."""
    issued = visible_invoices(auth).where(Invoice.status == InvoiceStatus.issued)
    rows = db.execute(issued.with_only_columns(invoice_total_expr(), invoice_paid_expr())).all()
    pairs = [(money(t), money(p)) for t, p in rows]
    total = money(sum((t for t, _ in pairs), ZERO))
    collected = money(sum((p for _, p in pairs), ZERO))
    due = money(sum((max(ZERO, t - p) for t, p in pairs), ZERO))
    return {"total": total, "collected": collected, "due": due}


@router.post("/invoices", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def create_invoice(
    body: InvoiceCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    for attempt in range(1, NUMBER_TRIES + 1):
        money_locks.lock_matters(db, auth, [body.matter_id])
        load_matter(db, auth, body.matter_id)
        client_id = body.client_id or default_client(db, auth, body.matter_id)
        check_file_client(db, auth, body.matter_id, client_id)
        if body.number:
            ensure_unique(db, auth, Invoice.number, body.number, DUPLICATE)
        invoice = Invoice(id=uuid.uuid4(), office_id=auth.office_id, matter_id=body.matter_id,
                          client_id=client_id, number=body.number or next_number(db, auth), due_on=body.due_on,
                          notes=body.notes, status=InvoiceStatus.draft,
                          created_by=auth.user_id, updated_by=auth.user_id)
        db.add(invoice)
        try:
            audit_create(db, auth, invoice)  # flushes: a number taken meanwhile fails here
            for line in body.lines:
                add_line(db, auth, invoice, line)
            db.commit()
        except IntegrityError:
            db.rollback()
            if body.number or attempt == NUMBER_TRIES:
                raise conflict(DUPLICATE)
            continue
        return full_invoice_out(db, auth, invoice.id)


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_invoice(db, auth, invoice_id)
    return full_invoice_out(db, auth, invoice_id)


@router.patch("/invoices/{invoice_id}", response_model=InvoiceOut)
def update_invoice(
    invoice_id: uuid.UUID,
    body: InvoiceUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    invoice = money_locks.lock_invoice(db, auth, invoice_id)
    changes = body.model_dump(exclude_unset=True)
    if "client_id" in changes and changes["client_id"] != invoice.client_id:
        require_draft(invoice, "change its client")
        check_file_client(db, auth, invoice.matter_id, changes["client_id"])
    if "number" in changes and changes["number"] != invoice.number:
        require_draft(invoice, "change its number")
        ensure_unique(db, auth, Invoice.number, changes["number"], DUPLICATE, exclude_id=invoice.id)
    if invoice.status == InvoiceStatus.cancelled and set(changes) - {"notes"}:
        raise conflict("A cancelled invoice can only get notes")
    before = snapshot(invoice)
    apply_changes(invoice, changes, auth)
    try:
        audit_update(db, auth, invoice, before)  # flushes: a number taken meanwhile fails here
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict(DUPLICATE)
    return full_invoice_out(db, auth, invoice_id)


@router.delete("/invoices/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(
    invoice_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    invoice = money_locks.lock_invoice(db, auth, invoice_id)
    require_draft(invoice, "be deleted; cancel it instead")
    lines = db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id,
                                                 InvoiceLine.deleted_at.is_(None))).all()
    untie_installments(db, auth, [line.id for line in lines])
    for line in lines:
        soft_delete(db, auth, line)
    soft_delete(db, auth, invoice)
    db.commit()


@router.post("/invoices/{invoice_id}/issue", response_model=InvoiceOut)
def issue_invoice(
    invoice_id: uuid.UUID,
    body: IssueIn | None = None,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    invoice = money_locks.lock_invoice(db, auth, invoice_id)
    require_draft(invoice, "be issued")
    has_lines = db.scalar(select(InvoiceLine.id).where(InvoiceLine.invoice_id == invoice.id,
                                                       InvoiceLine.deleted_at.is_(None)).limit(1))
    if has_lines is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "An invoice needs at least one line")
    before = snapshot(invoice)
    issued_on = (body.issued_on if body else None) or invoice.issued_on or office_today()
    apply_changes(invoice, {"status": InvoiceStatus.issued, "issued_on": issued_on}, auth)
    audit_update(db, auth, invoice, before)
    db.commit()
    return full_invoice_out(db, auth, invoice_id)


@router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceOut)
def cancel_invoice(
    invoice_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    invoice = money_locks.lock_invoice(db, auth, invoice_id)
    if invoice.status != InvoiceStatus.cancelled:
        paid = db.scalar(select(invoice_paid_expr()).where(Invoice.id == invoice.id))
        if money(paid) > 0:
            raise conflict("A paid invoice cannot be cancelled; release its payments first")
        line_ids = db.scalars(select(InvoiceLine.id).where(InvoiceLine.invoice_id == invoice.id)).all()
        untie_installments(db, auth, list(line_ids))
        before = snapshot(invoice)
        apply_changes(invoice, {"status": InvoiceStatus.cancelled}, auth)
        audit_update(db, auth, invoice, before)
        db.commit()
    return full_invoice_out(db, auth, invoice_id)


def lock_line(db: Session, auth: AuthContext, line_id: uuid.UUID) -> tuple[InvoiceLine, Invoice]:
    """Locks the line's invoice, and only then loads the line."""
    invoice_id = db.scalar(select(InvoiceLine.invoice_id).where(
        InvoiceLine.id == line_id, InvoiceLine.office_id == auth.office_id, InvoiceLine.deleted_at.is_(None)))
    if invoice_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINE_NOT_FOUND)
    invoice = money_locks.lock_invoice(db, auth, invoice_id)
    return get_or_404(db, auth, InvoiceLine, line_id, LINE_NOT_FOUND), invoice


@router.post("/invoices/{invoice_id}/lines", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def create_line(
    invoice_id: uuid.UUID,
    body: InvoiceLineIn,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    invoice = money_locks.lock_invoice(db, auth, invoice_id)
    require_draft(invoice, "get new lines")
    add_line(db, auth, invoice, body)
    db.commit()
    return full_invoice_out(db, auth, invoice_id)


@router.patch("/invoice-lines/{line_id}", response_model=InvoiceOut)
def update_line(
    line_id: uuid.UUID,
    body: InvoiceLineUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    line, invoice = lock_line(db, auth, line_id)
    require_draft(invoice, "have its lines changed")
    changes = body.model_dump(exclude_unset=True)
    tied = db.scalar(select(FeeInstallment.id).where(FeeInstallment.invoice_line_id == line.id,
                                                     FeeInstallment.deleted_at.is_(None)))
    if tied is not None and any(changes.get(k, getattr(line, k)) != getattr(line, k) for k in ("amount", "kind")):
        raise conflict("This line is tied to a fee instalment; untie it before changing amount or kind")
    before = snapshot(line)
    apply_changes(line, changes, auth)
    audit_update(db, auth, line, before)
    db.commit()
    return full_invoice_out(db, auth, invoice.id)


@router.delete("/invoice-lines/{line_id}", response_model=InvoiceOut)
def delete_line(
    line_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    line, invoice = lock_line(db, auth, line_id)
    require_draft(invoice, "have its lines removed")
    untie_installments(db, auth, [line.id])
    soft_delete(db, auth, line)
    db.commit()
    return full_invoice_out(db, auth, invoice.id)
