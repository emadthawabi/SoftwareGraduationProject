"""مقبوضات الموكل وتخصيصها: money received from a client, split over what the client owes.

Receipts are never deleted: a wrong one is voided, which releases its allocations.
Rules (application_context.md 5.2):
- an allocation has exactly one target: an invoice line or a fee instalment;
- an instalment tied to an invoice line is paid through that line only;
- a receipt's allocations never exceed the receipt, and never exceed what is owed.
Rows are locked while allocating, so two requests cannot over-allocate together
(the lock order is in services/money_locks.py).
"""
import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import (
    Page,
    apply_changes,
    check_lawyer,
    get_or_404,
    office_today,
    page_params,
    soft_delete,
    unprocessable,
    utcnow,
)
from app.api.matter_people import check_client
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.client import Client
from app.models.finance import (
    FeeInstallment,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    PaymentAllocation,
    PaymentMethod,
    Receipt,
    ReceiptEntryStatus,
)
from app.models.matter import Matter
from app.models.office import User
from app.models.shared import Attachment, MatterClient
from app.schemas.finance import AllocationIn, AllocationOut, ReceiptCreate, ReceiptOut, ReceiptUpdate, VoidIn
from app.services import money_locks
from app.services.audit import audit_create, audit_update, snapshot
from app.services.execs import ZERO, money
from app.services.finance import direct_installment_paid, line_paid

router = APIRouter(tags=["receipts"])

NOT_FOUND = "Receipt not found"
ALLOCATION_NOT_FOUND = "Allocation not found"


def conflict(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail)


# ----- loading and locking -----

def lock_receipt(db: Session, auth: AuthContext, receipt_id: uuid.UUID) -> Receipt:
    receipt = db.scalar(
        select(Receipt)
        .where(Receipt.id == receipt_id, Receipt.office_id == auth.office_id, Receipt.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if receipt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return receipt


def allocated(db: Session, receipt_id: uuid.UUID) -> Decimal:
    db.flush()
    return money(db.scalar(select(func.coalesce(func.sum(PaymentAllocation.amount), 0)).where(
        PaymentAllocation.receipt_id == receipt_id, PaymentAllocation.deleted_at.is_(None))))


def require_posted(receipt: Receipt) -> None:
    if receipt.entry_status != ReceiptEntryStatus.posted:
        raise conflict("This receipt is voided")


# ----- allocation targets -----

def invoice_target(db: Session, auth: AuthContext, receipt: Receipt, invoice_id: uuid.UUID) -> Invoice:
    """An issued invoice of the receipt's client, on a file that is not deleted. Locked."""
    invoice = db.scalar(
        select(Invoice).join(Matter, Matter.id == Invoice.matter_id)
        .where(Invoice.id == invoice_id, Invoice.office_id == auth.office_id, Invoice.deleted_at.is_(None),
               Matter.deleted_at.is_(None))
        .with_for_update(of=Invoice)
        .execution_options(populate_existing=True)
    )
    if invoice is None:
        raise unprocessable("The invoice was not found")
    if invoice.status != InvoiceStatus.issued:
        raise unprocessable("Only an issued invoice can be paid")
    if invoice.client_id != receipt.client_id:
        raise unprocessable("The invoice belongs to another client")
    return invoice


def allocation_targets(db: Session, auth: AuthContext,
                       bodies: list[AllocationIn]) -> tuple[set[uuid.UUID], set[uuid.UUID], set[uuid.UUID]]:
    """The files, invoices and instalments named, read as ids only, so they can be locked in order
    before anything is checked. Unknown ids are left to targets_of to refuse."""
    matters, invoices, installments = set(), set(), set()
    for body in bodies:
        if body.fee_installment_id is not None:
            query = select(FeeInstallment.matter_id, FeeInstallment.id).where(
                FeeInstallment.id == body.fee_installment_id, FeeInstallment.office_id == auth.office_id)
            found = installments
        else:
            query = select(Invoice.matter_id, Invoice.id).where(Invoice.office_id == auth.office_id)
            if body.invoice_id is not None:
                query = query.where(Invoice.id == body.invoice_id)
            else:
                query = query.join(InvoiceLine, InvoiceLine.invoice_id == Invoice.id).where(
                    InvoiceLine.id == body.invoice_line_id)
            found = invoices
        row = db.execute(query).first()
        if row is not None:
            matters.add(row[0])
            found.add(row[1])
    return matters, invoices, installments


def lock_targets(db: Session, auth: AuthContext, invoices: set[uuid.UUID], installments: set[uuid.UUID]) -> None:
    money_locks.lock_rows(db, auth, Invoice, invoices)
    money_locks.lock_rows(db, auth, FeeInstallment, installments)


def owed_lines(db: Session, auth: AuthContext, lines: list[InvoiceLine]) -> list[tuple[str, Any, Decimal]]:
    paid = line_paid(db, auth.office_id, [line.id for line in lines])
    return [("invoice_line_id", line.id, money(line.amount) - paid[line.id]) for line in lines]


def targets_of(db: Session, auth: AuthContext, receipt: Receipt, body: AllocationIn) -> list[tuple[str, Any, Decimal]]:
    """(target field, target id, amount still owed), in the order they are paid."""
    if body.invoice_id is not None:
        invoice = invoice_target(db, auth, receipt, body.invoice_id)
        lines = db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id,
                                                     InvoiceLine.deleted_at.is_(None))
                           .order_by(InvoiceLine.created_at, InvoiceLine.id)).all()
        return owed_lines(db, auth, list(lines))
    if body.invoice_line_id is not None:
        line = db.scalar(select(InvoiceLine).where(
            InvoiceLine.id == body.invoice_line_id, InvoiceLine.office_id == auth.office_id,
            InvoiceLine.deleted_at.is_(None)))
        if line is None:
            raise unprocessable("The invoice line was not found")
        invoice_target(db, auth, receipt, line.invoice_id)
        return owed_lines(db, auth, [line])
    item = db.scalar(
        select(FeeInstallment).join(Matter, Matter.id == FeeInstallment.matter_id)
        .where(FeeInstallment.id == body.fee_installment_id, FeeInstallment.office_id == auth.office_id,
               FeeInstallment.deleted_at.is_(None), Matter.deleted_at.is_(None))
        .with_for_update(of=FeeInstallment)
        .execution_options(populate_existing=True)
    )
    if item is None:
        raise unprocessable("The fee instalment was not found")
    if item.invoice_line_id is not None:
        raise unprocessable("This instalment is tied to an invoice line; pay the invoice line instead")
    linked = db.scalar(select(MatterClient.id).where(
        MatterClient.matter_id == item.matter_id, MatterClient.client_id == receipt.client_id,
        MatterClient.deleted_at.is_(None)))
    if linked is None:
        raise unprocessable("The receipt's client is not a client of this instalment's file")
    paid = direct_installment_paid(db, auth.office_id, [item.id])[item.id]
    return [("fee_installment_id", item.id, money(item.amount) - paid)]


def allocate(db: Session, auth: AuthContext, receipt: Receipt, body: AllocationIn) -> None:
    require_posted(receipt)
    left = money(receipt.amount) - allocated(db, receipt.id)
    if left <= 0:
        raise conflict("This receipt is already fully allocated")
    targets = [t for t in targets_of(db, auth, receipt, body) if t[2] > 0]
    owed = sum((t[2] for t in targets), ZERO)
    if owed <= 0:
        raise conflict("Nothing is owed on this target")
    amount = body.amount if body.amount is not None else min(owed, left)
    if amount > left:
        raise unprocessable(f"Only {left} of this receipt is left to allocate")
    if amount > owed:
        raise unprocessable(f"Only {owed} is owed on this target")
    for field, target_id, target_owed in targets:
        if amount <= 0:
            break
        take = min(amount, target_owed)
        allocation = PaymentAllocation(id=uuid.uuid4(), office_id=auth.office_id, receipt_id=receipt.id,
                                       amount=take, created_at=utcnow(),  # keeps their order within one request
                                       created_by=auth.user_id, updated_by=auth.user_id,
                                       **{field: target_id})
        db.add(allocation)
        audit_create(db, auth, allocation)
        amount -= take


# ----- output -----

def allocations_of(db: Session, receipt_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict]]:
    result: dict[uuid.UUID, list[dict]] = {i: [] for i in receipt_ids}
    if not receipt_ids:
        return result
    rows = db.execute(
        select(PaymentAllocation, InvoiceLine, Invoice, FeeInstallment)
        .outerjoin(InvoiceLine, InvoiceLine.id == PaymentAllocation.invoice_line_id)
        .outerjoin(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .outerjoin(FeeInstallment, FeeInstallment.id == PaymentAllocation.fee_installment_id)
        .where(PaymentAllocation.receipt_id.in_(receipt_ids), PaymentAllocation.deleted_at.is_(None))
        .order_by(PaymentAllocation.created_at, PaymentAllocation.id)
    ).all()
    for allocation, line, invoice, installment in rows:
        data = AllocationOut.model_validate(allocation).model_dump()
        if line is not None:
            data.update(invoice_id=invoice.id, invoice_number=invoice.number, matter_id=invoice.matter_id,
                        description=line.description)
        else:
            data.update(matter_id=installment.matter_id, description="قسط أتعاب")
        result[allocation.receipt_id].append(data)
    return result


def receipts_out(db: Session, receipts: list[Receipt]) -> list[dict[str, Any]]:
    ids = [r.id for r in receipts]
    allocations = allocations_of(db, ids)
    clients = dict(db.execute(select(Client.id, Client.name).where(
        Client.id.in_({r.client_id for r in receipts}))).all()) if receipts else {}
    users = dict(db.execute(select(User.id, User.name).where(
        User.id.in_({r.received_by_id for r in receipts if r.received_by_id}))).all()) if receipts else {}
    result = []
    for receipt in receipts:
        data = ReceiptOut.model_validate(receipt).model_dump()
        total = money(sum((a["amount"] for a in allocations[receipt.id]), ZERO))
        posted = receipt.entry_status == ReceiptEntryStatus.posted
        data.update(client_name=clients.get(receipt.client_id), received_by_name=users.get(receipt.received_by_id),
                    allocations=allocations[receipt.id], allocated=total,
                    unallocated=money(receipt.amount) - total if posted else ZERO)
        result.append(data)
    return result


def receipt_out(db: Session, receipt: Receipt) -> dict[str, Any]:
    db.refresh(receipt)
    return receipts_out(db, [receipt])[0]


def check_receipt_attachment(db: Session, auth: AuthContext, attachment_id: uuid.UUID | None,
                             client_id: uuid.UUID) -> None:
    """The receipt file must be one of this client's attachments or a general office document."""
    if attachment_id is None:
        return
    found = db.scalar(select(Attachment.id).where(
        Attachment.id == attachment_id, Attachment.office_id == auth.office_id, Attachment.deleted_at.is_(None),
        Attachment.matter_id.is_(None),
        (Attachment.client_id == client_id) | Attachment.client_id.is_(None)))
    if found is None:
        raise unprocessable("receipt_attachment_id must be an attachment of this client or a general office document")


# ----- endpoints -----

@router.get("/receipts", response_model=list[ReceiptOut])
def list_receipts(
    client_id: uuid.UUID | None = None,
    method: PaymentMethod | None = None,
    entry_status: ReceiptEntryStatus | None = Query(default=None, alias="status"),
    unallocated: bool = False,
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = select(Receipt).where(Receipt.office_id == auth.office_id, Receipt.deleted_at.is_(None))
    if client_id is not None:
        query = query.where(Receipt.client_id == client_id)
    if method is not None:
        query = query.where(Receipt.method == method)
    if entry_status is not None:
        query = query.where(Receipt.entry_status == entry_status)
    if unallocated:
        used = (select(func.coalesce(func.sum(PaymentAllocation.amount), 0))
                .where(PaymentAllocation.receipt_id == Receipt.id, PaymentAllocation.deleted_at.is_(None))
                .scalar_subquery())
        query = query.where(Receipt.entry_status == ReceiptEntryStatus.posted, Receipt.amount > used)
    if date_from is not None:
        query = query.where(Receipt.received_on >= date_from)
    if date_to is not None:
        query = query.where(Receipt.received_on <= date_to)
    query = (query.order_by(Receipt.received_on.desc(), Receipt.created_at.desc(), Receipt.id)
             .limit(page.limit).offset(page.offset))
    return receipts_out(db, list(db.scalars(query).all()))


@router.post("/receipts", response_model=ReceiptOut, status_code=status.HTTP_201_CREATED)
def create_receipt(
    body: ReceiptCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matters, invoices, installments = allocation_targets(db, auth, body.allocations)
    money_locks.lock_matters(db, auth, matters)
    money_locks.lock_client(db, auth, body.client_id)  # so the client is not deleted meanwhile
    check_client(db, auth, body.client_id)
    check_receipt_attachment(db, auth, body.receipt_attachment_id, body.client_id)
    if body.received_by_id is not None:
        check_lawyer(db, auth, body.received_by_id, "received_by_id")
    data = body.model_dump(exclude={"allocations"})
    data["received_on"] = data["received_on"] or office_today()
    data["received_by_id"] = data["received_by_id"] or auth.user_id
    receipt = Receipt(id=uuid.uuid4(), office_id=auth.office_id, entry_status=ReceiptEntryStatus.posted,
                      created_by=auth.user_id, updated_by=auth.user_id, **data)
    lock_targets(db, auth, invoices, installments)
    db.add(receipt)
    audit_create(db, auth, receipt)
    for allocation in body.allocations:
        allocate(db, auth, receipt, allocation)
    db.commit()
    return receipt_out(db, receipt)


@router.get("/receipts/{receipt_id}", response_model=ReceiptOut)
def get_receipt(
    receipt_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return receipts_out(db, [get_or_404(db, auth, Receipt, receipt_id, NOT_FOUND)])[0]


@router.patch("/receipts/{receipt_id}", response_model=ReceiptOut)
def update_receipt(
    receipt_id: uuid.UUID,
    body: ReceiptUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    receipt = lock_receipt(db, auth, receipt_id)
    require_posted(receipt)
    changes = body.model_dump(exclude_unset=True)
    if "amount" in changes and money(changes["amount"]) < allocated(db, receipt.id):
        raise conflict("The amount cannot be less than what is already allocated; release allocations first")
    if "receipt_attachment_id" in changes:
        check_receipt_attachment(db, auth, changes["receipt_attachment_id"], receipt.client_id)
    if changes.get("received_by_id") is not None and changes["received_by_id"] != receipt.received_by_id:
        check_lawyer(db, auth, changes["received_by_id"], "received_by_id")
    before = snapshot(receipt)
    apply_changes(receipt, changes, auth)
    audit_update(db, auth, receipt, before)
    db.commit()
    return receipt_out(db, receipt)


@router.post("/receipts/{receipt_id}/void", response_model=ReceiptOut)
def void_receipt(
    receipt_id: uuid.UUID,
    body: VoidIn | None = None,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    """Voiding releases every allocation of the receipt. It cannot be undone; enter a new receipt."""
    receipt = lock_receipt(db, auth, receipt_id)
    if receipt.entry_status == ReceiptEntryStatus.posted:
        for allocation in db.scalars(select(PaymentAllocation).where(
                PaymentAllocation.receipt_id == receipt.id, PaymentAllocation.deleted_at.is_(None))).all():
            soft_delete(db, auth, allocation)
        before = snapshot(receipt)
        apply_changes(receipt, {"entry_status": ReceiptEntryStatus.voided}, auth)
        reason = body.reason if body else None
        audit_update(db, auth, receipt, before, extra={"void_reason": reason} if reason else None)
        db.commit()
    return receipt_out(db, receipt)


@router.post("/receipts/{receipt_id}/allocations", response_model=ReceiptOut, status_code=status.HTTP_201_CREATED)
def add_allocation(
    receipt_id: uuid.UUID,
    body: AllocationIn,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matters, invoices, installments = allocation_targets(db, auth, [body])
    money_locks.lock_matters(db, auth, matters)
    receipt = lock_receipt(db, auth, receipt_id)
    lock_targets(db, auth, invoices, installments)
    allocate(db, auth, receipt, body)
    db.commit()
    return receipt_out(db, receipt)


@router.delete("/allocations/{allocation_id}", response_model=ReceiptOut)
def release_allocation(
    allocation_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    receipt_id = db.scalar(select(PaymentAllocation.receipt_id).where(
        PaymentAllocation.id == allocation_id, PaymentAllocation.office_id == auth.office_id,
        PaymentAllocation.deleted_at.is_(None)))
    if receipt_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ALLOCATION_NOT_FOUND)
    receipt = lock_receipt(db, auth, receipt_id)
    # Loaded only now: another request may have released it while we waited.
    allocation = get_or_404(db, auth, PaymentAllocation, allocation_id, ALLOCATION_NOT_FOUND)
    soft_delete(db, auth, allocation)
    db.commit()
    return receipt_out(db, receipt)
