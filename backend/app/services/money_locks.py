"""Row locks and "there is money here" refusals.

A check on money is only safe when nobody can change the answer before we write, so every
change locks first and checks after. To avoid deadlocks, every request takes the locks it
needs in this one order:

    1. matter        (several: by id)
    2. client
    3. receipt
    4. invoices      (several: by id)
    5. instalments   (several: by id)

The matter lock comes first for all money on a file, so deleting a file and adding money
to it can never pass each other. Anything read before a lock may be out of date: before
locking read only ids, and load rows after (or with populate_existing).

SQLite (quick tests) ignores FOR UPDATE; PostgreSQL also has the rules of migration 0005.
"""
import uuid
from collections.abc import Iterable
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthContext
from app.models.client import Client
from app.models.execution import ExecDisbursement, ExecPayment
from app.models.finance import (
    FeeInstallment,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    PaymentAllocation,
    Receipt,
    ReceiptEntryStatus,
)
from app.models.matter import Matter
from app.services.finance import counted_allocations

FILE_HAS_MONEY = "This file has invoices or payments: archive it instead"
CLIENT_HAS_MONEY = "This client has invoices or receipts"
INVOICE_NOT_FOUND = "Invoice not found"
INSTALLMENT_NOT_FOUND = "Fee instalment not found"


def lock_rows(db: Session, auth: AuthContext, model: Any, ids: Iterable[uuid.UUID],
              allow_references: bool = False) -> None:
    """Locks rows in the same order for everybody: sorted by id. With allow_references other requests
    can still add rows that point here (FOR NO KEY UPDATE)."""
    ids = list(ids)
    if not ids:
        return
    db.execute(select(model.id).where(model.id.in_(ids), model.office_id == auth.office_id)
               .order_by(model.id).with_for_update(key_share=allow_references))


def lock_matters(db: Session, auth: AuthContext, ids: Iterable[uuid.UUID]) -> None:
    lock_rows(db, auth, Matter, ids, allow_references=True)


def lock_client(db: Session, auth: AuthContext, client_id: uuid.UUID) -> None:
    lock_rows(db, auth, Client, [client_id], allow_references=True)


def lock_invoice(db: Session, auth: AuthContext, invoice_id: uuid.UUID) -> Invoice:
    """The invoice's file, then the invoice itself, re-read after any wait."""
    matter_id = db.scalar(select(Invoice.matter_id).where(
        Invoice.id == invoice_id, Invoice.office_id == auth.office_id))
    if matter_id is not None:
        lock_matters(db, auth, [matter_id])
    invoice = db.scalar(
        select(Invoice).join(Matter, Matter.id == Invoice.matter_id)
        .where(Invoice.id == invoice_id, Invoice.office_id == auth.office_id, Invoice.deleted_at.is_(None),
               Matter.deleted_at.is_(None))
        .with_for_update(of=Invoice)
        .execution_options(populate_existing=True))
    if invoice is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, INVOICE_NOT_FOUND)
    return invoice


def lock_installment(db: Session, auth: AuthContext, item_id: uuid.UUID) -> FeeInstallment:
    """The instalment's file, then the instalment itself, re-read after any wait."""
    matter_id = db.scalar(select(FeeInstallment.matter_id).where(
        FeeInstallment.id == item_id, FeeInstallment.office_id == auth.office_id))
    if matter_id is not None:
        lock_matters(db, auth, [matter_id])
    item = db.scalar(
        select(FeeInstallment)
        .where(FeeInstallment.id == item_id, FeeInstallment.office_id == auth.office_id,
               FeeInstallment.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, INSTALLMENT_NOT_FOUND)
    return item


def _exists(db: Session, query: Any) -> bool:
    return db.scalar(query.limit(1)) is not None


def refuse_if_money(db: Session, auth: AuthContext, matter_id: uuid.UUID) -> None:
    """A file with money cannot be deleted: deleting would hide it. Call lock_matters first.
    Drafts, unpaid instalments and expenses do not block."""
    office_id = auth.office_id
    paid = counted_allocations().with_only_columns(PaymentAllocation.id).where(
        PaymentAllocation.office_id == office_id)
    queries = (
        select(Invoice.id).where(Invoice.office_id == office_id, Invoice.matter_id == matter_id,
                                 Invoice.status == InvoiceStatus.issued, Invoice.deleted_at.is_(None)),
        paid.join(InvoiceLine, InvoiceLine.id == PaymentAllocation.invoice_line_id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id).where(Invoice.matter_id == matter_id),
        paid.join(FeeInstallment, FeeInstallment.id == PaymentAllocation.fee_installment_id)
        .where(FeeInstallment.matter_id == matter_id),
        select(ExecPayment.id).where(ExecPayment.office_id == office_id, ExecPayment.exec_id == matter_id,
                                     ExecPayment.deleted_at.is_(None)),
        select(ExecDisbursement.id).where(
            ExecDisbursement.office_id == office_id, ExecDisbursement.exec_id == matter_id,
            ExecDisbursement.deleted_at.is_(None)),
    )
    if any(_exists(db, query) for query in queries):
        raise HTTPException(status.HTTP_409_CONFLICT, FILE_HAS_MONEY)


def refuse_unlink_with_money(db: Session, auth: AuthContext, matter_id: uuid.UUID, client_id: uuid.UUID) -> None:
    """Without the link the client's invoice could never be paid. Call lock_matters first."""
    invoices = select(Invoice.id).where(
        Invoice.office_id == auth.office_id, Invoice.matter_id == matter_id, Invoice.client_id == client_id,
        Invoice.status != InvoiceStatus.cancelled, Invoice.deleted_at.is_(None))
    handovers = select(ExecDisbursement.id).where(
        ExecDisbursement.office_id == auth.office_id, ExecDisbursement.exec_id == matter_id,
        ExecDisbursement.client_id == client_id, ExecDisbursement.deleted_at.is_(None))
    if _exists(db, invoices) or _exists(db, handovers):
        raise HTTPException(status.HTTP_409_CONFLICT, CLIENT_HAS_MONEY)


def refuse_client_delete_with_money(db: Session, auth: AuthContext, client_id: uuid.UUID) -> None:
    """Call lock_client first. Invoices of deleted files are not counted: nobody could cancel them."""
    receipts = select(Receipt.id).where(
        Receipt.office_id == auth.office_id, Receipt.client_id == client_id, Receipt.deleted_at.is_(None),
        Receipt.entry_status != ReceiptEntryStatus.voided)
    invoices = select(Invoice.id).join(Matter, Matter.id == Invoice.matter_id).where(
        Invoice.office_id == auth.office_id, Invoice.client_id == client_id,
        Invoice.status != InvoiceStatus.cancelled, Invoice.deleted_at.is_(None), Matter.deleted_at.is_(None))
    if _exists(db, receipts) or _exists(db, invoices):
        raise HTTPException(status.HTTP_409_CONFLICT, CLIENT_HAS_MONEY)
