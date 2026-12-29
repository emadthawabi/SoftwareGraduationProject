"""دفعات الأتعاب: the agreed fee of a file, split into instalments.

An instalment can be tied to one `fees` line of an invoice on the same file. While
tied it is paid through that line only, never by its own allocations.
"""
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import apply_changes, get_or_404, load_matter, office_today, unprocessable, utcnow
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.finance import FeeInstallment, Invoice, InvoiceLine, InvoiceLineKind, InvoiceStatus
from app.schemas.finance import FeeInstallmentCreate, FeeInstallmentOut, FeeInstallmentUpdate, PaymentStatus
from app.services import money_locks
from app.services.audit import audit_create, audit_delete, audit_update, snapshot
from app.services.execs import ZERO, money
from app.services.finance import direct_installment_paid, installment_paid, line_paid, payment_status

router = APIRouter(tags=["fee instalments"])

NOT_FOUND = money_locks.INSTALLMENT_NOT_FOUND


def conflict(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail)


def load_installment(db: Session, auth: AuthContext, item_id: uuid.UUID) -> FeeInstallment:
    item = get_or_404(db, auth, FeeInstallment, item_id, NOT_FOUND)
    load_matter(db, auth, item.matter_id)
    return item


def lock_installment(db: Session, auth: AuthContext, item_id: uuid.UUID) -> FeeInstallment:
    """load_installment for a change: locked first, checked after."""
    item = money_locks.lock_installment(db, auth, item_id)
    load_matter(db, auth, item.matter_id)
    return item


def installments_out(db: Session, auth: AuthContext, items: list[FeeInstallment]) -> list[dict[str, Any]]:
    paid = installment_paid(db, auth.office_id, items)
    line_ids = [i.invoice_line_id for i in items if i.invoice_line_id is not None]
    invoices = {}
    if line_ids:
        invoices = {line_id: (invoice_id, number) for line_id, invoice_id, number in db.execute(
            select(InvoiceLine.id, Invoice.id, Invoice.number)
            .join(Invoice, Invoice.id == InvoiceLine.invoice_id).where(InvoiceLine.id.in_(line_ids)))}
    today = office_today()
    result = []
    for item in items:
        data = FeeInstallmentOut.model_validate(item).model_dump()
        amount = money(item.amount)
        status_ = payment_status(amount, paid[item.id])
        invoice_id, number = invoices.get(item.invoice_line_id, (None, None))
        data.update(paid=paid[item.id], remaining=max(ZERO, amount - paid[item.id]), payment_status=status_,
                    overdue=item.due_on is not None and item.due_on < today and status_ != PaymentStatus.paid,
                    invoice_id=invoice_id, invoice_number=number)
        result.append(data)
    return result


def check_tie(db: Session, auth: AuthContext, item: FeeInstallment, line_id: uuid.UUID,
              amount: Any = None) -> None:
    """Tie only to an unused `fees` line of a live invoice on the same file, with the same amount."""
    row = db.execute(
        select(InvoiceLine, Invoice).join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(InvoiceLine.id == line_id, InvoiceLine.office_id == auth.office_id,
               InvoiceLine.deleted_at.is_(None), Invoice.deleted_at.is_(None))
    ).first()
    if row is None or row[1].matter_id != item.matter_id:
        raise unprocessable("invoice_line_id must be a line of an invoice on the same file")
    line, invoice = row
    if invoice.status == InvoiceStatus.cancelled:
        raise unprocessable("The invoice is cancelled")
    if line.kind != InvoiceLineKind.fees:
        raise unprocessable("Only a fees line can be tied to a fee instalment")
    if money(line.amount) != money(item.amount if amount is None else amount):
        raise unprocessable("The line amount must equal the instalment amount")
    taken = db.scalar(select(FeeInstallment.id).where(
        FeeInstallment.invoice_line_id == line_id, FeeInstallment.id != item.id))
    if taken is not None:
        raise conflict("This line is already tied to another instalment")
    if direct_installment_paid(db, auth.office_id, [item.id])[item.id] > 0:
        raise conflict("This instalment already has its own payments; it cannot be paid through a line too")


def check_untie(db: Session, auth: AuthContext, item: FeeInstallment) -> None:
    if item.invoice_line_id is not None and line_paid(db, auth.office_id, [item.invoice_line_id])[item.invoice_line_id] > 0:
        raise conflict("The tied invoice line has payments; it cannot be untied")


@router.get("/matters/{matter_id}/fee-installments", response_model=list[FeeInstallmentOut])
def list_installments(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    items = db.scalars(
        select(FeeInstallment)
        .where(FeeInstallment.matter_id == matter_id, FeeInstallment.office_id == auth.office_id,
               FeeInstallment.deleted_at.is_(None))
        .order_by(FeeInstallment.due_on.is_(None), FeeInstallment.due_on, FeeInstallment.created_at,
                  FeeInstallment.id)
    ).all()
    return installments_out(db, auth, list(items))


@router.post("/matters/{matter_id}/fee-installments", response_model=FeeInstallmentOut,
             status_code=status.HTTP_201_CREATED)
def create_installment(
    matter_id: uuid.UUID,
    body: FeeInstallmentCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    money_locks.lock_matters(db, auth, [matter_id])
    load_matter(db, auth, matter_id)
    item = FeeInstallment(id=uuid.uuid4(), matter_id=matter_id, office_id=auth.office_id,
                          created_by=auth.user_id, updated_by=auth.user_id, **body.model_dump())
    if item.invoice_line_id is not None:
        check_tie(db, auth, item, item.invoice_line_id)
    db.add(item)
    audit_create(db, auth, item)
    db.commit()
    db.refresh(item)
    return installments_out(db, auth, [item])[0]


@router.get("/fee-installments/{item_id}", response_model=FeeInstallmentOut)
def get_installment(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return installments_out(db, auth, [load_installment(db, auth, item_id)])[0]


@router.patch("/fee-installments/{item_id}", response_model=FeeInstallmentOut)
def update_installment(
    item_id: uuid.UUID,
    body: FeeInstallmentUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    item = lock_installment(db, auth, item_id)
    changes = body.model_dump(exclude_unset=True)
    old_line = item.invoice_line_id
    new_line = changes.get("invoice_line_id", old_line)
    if new_line != old_line:
        check_untie(db, auth, item)
    if "amount" in changes and money(changes["amount"]) != money(item.amount):
        if old_line is not None and new_line == old_line:
            raise conflict("A tied instalment cannot change its amount; untie it first")
        if new_line is None and money(changes["amount"]) < direct_installment_paid(db, auth.office_id, [item.id])[item.id]:
            raise conflict("The amount cannot be less than what was already paid")
    if new_line is not None and new_line != old_line:
        check_tie(db, auth, item, new_line, changes.get("amount"))
    before = snapshot(item)
    apply_changes(item, changes, auth)
    audit_update(db, auth, item, before)
    db.commit()
    db.refresh(item)
    return installments_out(db, auth, [item])[0]


@router.delete("/fee-installments/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_installment(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    item = lock_installment(db, auth, item_id)
    if direct_installment_paid(db, auth.office_id, [item.id])[item.id] > 0:
        raise conflict("This instalment has payments; release them first")
    before = snapshot(item)
    item.invoice_line_id = None  # frees the line: the unique constraint also counts deleted rows
    item.deleted_at = utcnow()
    item.updated_by = auth.user_id
    audit_delete(db, auth, item, before)
    db.commit()
