"""Money summaries of a client and of a file. Everything here is calculated."""
import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import get_or_404, load_matter
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.client import Client
from app.models.finance import (
    FeeInstallment,
    Invoice,
    InvoiceLine,
    InvoiceLineKind,
    InvoiceStatus,
    PaymentAllocation,
    Receipt,
    ReceiptEntryStatus,
)
from app.models.matter import Matter
from app.models.shared import Expense, ExpenseKind, MatterClient
from app.schemas.finance import ClientFinance, MatterFinance
from app.services.execs import ZERO, money
from app.services.finance import (
    counted_allocations,
    direct_installment_paid,
    installment_paid,
    invoice_paid_expr,
    invoice_total_expr,
)

router = APIRouter(tags=["finance summaries"])


def issued_invoices(db: Session, auth: AuthContext, *conditions: Any) -> dict[str, Decimal]:
    rows = db.execute(
        select(invoice_total_expr(), invoice_paid_expr())
        .select_from(Invoice).join(Matter, Matter.id == Invoice.matter_id)
        .where(Invoice.office_id == auth.office_id, Invoice.deleted_at.is_(None), Matter.deleted_at.is_(None),
               Invoice.status == InvoiceStatus.issued, *conditions)
    ).all()
    pairs = [(money(t), money(p)) for t, p in rows]
    return {"invoiced": money(sum((t for t, _ in pairs), ZERO)),
            "invoice_paid": money(sum((p for _, p in pairs), ZERO)),
            "invoice_due": money(sum((max(ZERO, t - p) for t, p in pairs), ZERO))}


def installments(db: Session, auth: AuthContext, matter_ids: list[uuid.UUID]) -> dict[str, Decimal]:
    items = list(db.scalars(select(FeeInstallment).where(
        FeeInstallment.office_id == auth.office_id, FeeInstallment.matter_id.in_(matter_ids),
        FeeInstallment.deleted_at.is_(None))).all()) if matter_ids else []
    paid = installment_paid(db, auth.office_id, items)
    return {"installments_total": money(sum((money(i.amount) for i in items), ZERO)),
            "installments_paid": money(sum(paid.values(), ZERO))}


def expense_total(db: Session, auth: AuthContext, matter_id: uuid.UUID, kind: ExpenseKind) -> Decimal:
    return money(db.scalar(select(func.coalesce(func.sum(Expense.amount), 0)).where(
        Expense.office_id == auth.office_id, Expense.matter_id == matter_id, Expense.deleted_at.is_(None),
        Expense.kind == kind)))


@router.get("/matters/{matter_id}/finance", response_model=MatterFinance)
def matter_finance(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    matter = load_matter(db, auth, matter_id)
    fees_lines_paid = money(db.scalar(
        counted_allocations()
        .with_only_columns(func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .join(InvoiceLine, InvoiceLine.id == PaymentAllocation.invoice_line_id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.matter_id == matter_id, Invoice.deleted_at.is_(None), InvoiceLine.deleted_at.is_(None),
               InvoiceLine.kind == InvoiceLineKind.fees)
    ))
    untied = list(db.scalars(select(FeeInstallment.id).where(
        FeeInstallment.matter_id == matter_id, FeeInstallment.deleted_at.is_(None),
        FeeInstallment.invoice_line_id.is_(None))).all())
    direct = money(sum(direct_installment_paid(db, auth.office_id, untied).values(), ZERO))
    return {
        "agreed_fee": matter.agreed_fee,
        "fee_paid": fees_lines_paid + direct,
        **installments(db, auth, [matter_id]),
        **issued_invoices(db, auth, Invoice.matter_id == matter_id),
        "expenses": expense_total(db, auth, matter_id, ExpenseKind.expense),
        "paid_fees": expense_total(db, auth, matter_id, ExpenseKind.paid_fee),
    }


@router.get("/clients/{client_id}/finance", response_model=ClientFinance)
def client_finance(
    client_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    get_or_404(db, auth, Client, client_id, "Client not found")
    files = db.execute(
        select(Matter.id, Matter.agreed_fee).join(MatterClient, MatterClient.matter_id == Matter.id)
        .where(MatterClient.client_id == client_id, MatterClient.office_id == auth.office_id,
               MatterClient.deleted_at.is_(None), Matter.deleted_at.is_(None))
    ).all()
    received = money(db.scalar(select(func.coalesce(func.sum(Receipt.amount), 0)).where(
        Receipt.office_id == auth.office_id, Receipt.client_id == client_id, Receipt.deleted_at.is_(None),
        Receipt.entry_status == ReceiptEntryStatus.posted)))
    used = money(db.scalar(
        counted_allocations()
        .with_only_columns(func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .where(Receipt.office_id == auth.office_id, Receipt.client_id == client_id)
    ))
    return {
        "agreed_fees": money(sum((money(fee) for _, fee in files if fee is not None), ZERO)),
        **issued_invoices(db, auth, Invoice.client_id == client_id),
        **installments(db, auth, [matter_id for matter_id, _ in files]),
        "received": received,
        "unallocated": received - used,
    }
