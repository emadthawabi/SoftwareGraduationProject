"""Money calculations. Paid amounts and payment statuses are never stored:
they always come from payment_allocations of receipts that are not voided.

An instalment tied to an invoice line has no allocations of its own; it is paid
through that line, so nothing is counted twice.
"""
import uuid
from collections.abc import Iterable
from decimal import Decimal

from sqlalchemy import func, select

from app.models.finance import (
    FeeInstallment,
    Invoice,
    InvoiceLine,
    InvoiceLineKind,
    PaymentAllocation,
    Receipt,
    ReceiptEntryStatus,
)
from app.schemas.finance import PaymentStatus
from app.services.execs import ZERO, money


def counted_allocations():
    """Allocations that count: not deleted, on a receipt that is not deleted or voided."""
    return (
        select(PaymentAllocation)
        .join(Receipt, Receipt.id == PaymentAllocation.receipt_id)
        .where(PaymentAllocation.deleted_at.is_(None), Receipt.deleted_at.is_(None),
               Receipt.entry_status == ReceiptEntryStatus.posted)
    )


def line_paid_expr(line_id_column):
    """SQL: paid amount of an invoice line."""
    return (
        counted_allocations()
        .with_only_columns(func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .where(PaymentAllocation.invoice_line_id == line_id_column)
        .scalar_subquery()
    )


def invoice_total_expr():
    """SQL: total of the invoice in the outer query."""
    return (
        select(func.coalesce(func.sum(InvoiceLine.amount), 0))
        .where(InvoiceLine.invoice_id == Invoice.id, InvoiceLine.deleted_at.is_(None))
        .scalar_subquery()
    )


def invoice_paid_expr():
    """SQL: paid amount of the invoice in the outer query."""
    return (
        counted_allocations()
        .with_only_columns(func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .join(InvoiceLine, InvoiceLine.id == PaymentAllocation.invoice_line_id)
        .where(InvoiceLine.invoice_id == Invoice.id, InvoiceLine.deleted_at.is_(None))
        .scalar_subquery()
    )


def line_paid(db, office_id: uuid.UUID, line_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    ids = list(line_ids)
    result = {i: ZERO for i in ids}
    if not ids:
        return result
    rows = db.execute(
        counted_allocations()
        .with_only_columns(PaymentAllocation.invoice_line_id, func.sum(PaymentAllocation.amount))
        .where(PaymentAllocation.office_id == office_id, PaymentAllocation.invoice_line_id.in_(ids))
        .group_by(PaymentAllocation.invoice_line_id)
    ).all()
    for line_id, total in rows:
        result[line_id] = money(total)
    return result


def payment_status(total: Decimal, paid: Decimal) -> PaymentStatus:
    if paid <= 0:
        return PaymentStatus.unpaid
    return PaymentStatus.paid if paid >= total else PaymentStatus.partial


def direct_installment_paid(db, office_id: uuid.UUID,
                            installment_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Allocations made straight to instalments (only allowed while not tied to a line)."""
    ids = list(installment_ids)
    result = {i: ZERO for i in ids}
    if not ids:
        return result
    rows = db.execute(
        counted_allocations()
        .with_only_columns(PaymentAllocation.fee_installment_id, func.sum(PaymentAllocation.amount))
        .where(PaymentAllocation.office_id == office_id, PaymentAllocation.fee_installment_id.in_(ids))
        .group_by(PaymentAllocation.fee_installment_id)
    ).all()
    for installment_id, total in rows:
        result[installment_id] = money(total)
    return result


def installment_paid(db, office_id: uuid.UUID, installments: list[FeeInstallment]) -> dict[uuid.UUID, Decimal]:
    """Paid per instalment: through its invoice line when tied, otherwise its own allocations.
    Never both, so nothing is counted twice. Capped at the instalment amount."""
    direct = direct_installment_paid(db, office_id, [i.id for i in installments if i.invoice_line_id is None])
    through = line_paid(db, office_id, [i.invoice_line_id for i in installments if i.invoice_line_id is not None])
    result = {}
    for item in installments:
        paid = through[item.invoice_line_id] if item.invoice_line_id is not None else direct[item.id]
        result[item.id] = min(paid, money(item.amount))
    return result


def fee_paid_by_matter(db, office_id: uuid.UUID, matter_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Fees received per file (المدفوع من الأتعاب): payments on `fees` invoice lines plus payments
    made straight to untied instalments. A tied instalment is paid through its line, so it is
    already in the first part and never counted twice."""
    ids = list(matter_ids)
    result = {i: ZERO for i in ids}
    if not ids:
        return result
    through_lines = db.execute(
        counted_allocations()
        .with_only_columns(Invoice.matter_id, func.sum(PaymentAllocation.amount))
        .join(InvoiceLine, InvoiceLine.id == PaymentAllocation.invoice_line_id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.office_id == office_id, Invoice.matter_id.in_(ids), Invoice.deleted_at.is_(None),
               InvoiceLine.deleted_at.is_(None), InvoiceLine.kind == InvoiceLineKind.fees)
        .group_by(Invoice.matter_id)
    ).all()
    direct = db.execute(
        counted_allocations()
        .with_only_columns(FeeInstallment.matter_id, func.sum(PaymentAllocation.amount))
        .join(FeeInstallment, FeeInstallment.id == PaymentAllocation.fee_installment_id)
        .where(FeeInstallment.office_id == office_id, FeeInstallment.matter_id.in_(ids),
               FeeInstallment.deleted_at.is_(None), FeeInstallment.invoice_line_id.is_(None))
        .group_by(FeeInstallment.matter_id)
    ).all()
    for matter_id, total in [*through_lines, *direct]:
        result[matter_id] = money(result[matter_id] + money(total))
    return result
