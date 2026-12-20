import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from pydantic import model_validator

from app.models.finance import InvoiceLineKind, InvoiceStatus, PaymentMethod, ReceiptEntryStatus
from app.models.matter import MatterType
from app.schemas.common import InModel, LongText, OutModel, PatchModel, PositiveMoney


class PaymentStatus(str, enum.Enum):
    """Calculated, never stored."""
    unpaid = "unpaid"    # غير مسدّدة
    partial = "partial"  # مسدّدة جزئياً
    paid = "paid"        # مسدّدة


class InvoiceLineIn(InModel):
    description: str = Field(min_length=1, max_length=300)
    kind: InvoiceLineKind = InvoiceLineKind.fees
    amount: PositiveMoney


class InvoiceLineUpdate(PatchModel):
    not_null = ("description", "kind", "amount")

    description: str | None = Field(default=None, min_length=1, max_length=300)
    kind: InvoiceLineKind | None = None
    amount: PositiveMoney | None = None


class InvoiceLineOut(OutModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    description: str
    kind: InvoiceLineKind
    amount: Decimal
    paid: Decimal = Decimal("0.00")
    created_at: datetime
    updated_at: datetime


class InvoiceCreate(InModel):
    matter_id: uuid.UUID
    client_id: uuid.UUID | None = None
    number: str | None = Field(default=None, min_length=1, max_length=50)
    due_on: date | None = None
    notes: LongText | None = None
    lines: list[InvoiceLineIn] = Field(default=[], max_length=100)


class InvoiceUpdate(PatchModel):
    not_null = ("client_id", "number")

    client_id: uuid.UUID | None = None
    number: str | None = Field(default=None, min_length=1, max_length=50)
    due_on: date | None = None
    notes: LongText | None = None


class IssueIn(InModel):
    issued_on: date | None = None


class InvoiceOut(OutModel):
    id: uuid.UUID
    matter_id: uuid.UUID
    matter_type: MatterType | None = None
    matter_title: str | None = None
    internal_no: str | None = None
    client_id: uuid.UUID
    client_name: str | None = None
    number: str
    issued_on: date | None
    due_on: date | None
    status: InvoiceStatus
    notes: str | None
    lines: list[InvoiceLineOut] = []
    total: Decimal = Decimal("0.00")
    paid: Decimal = Decimal("0.00")
    remaining: Decimal = Decimal("0.00")
    payment_status: PaymentStatus = PaymentStatus.unpaid
    created_at: datetime
    updated_at: datetime


class InvoiceSummary(OutModel):
    total: Decimal
    collected: Decimal
    due: Decimal


class FeeInstallmentCreate(InModel):
    amount: PositiveMoney
    due_on: date | None = None
    invoice_line_id: uuid.UUID | None = None


class FeeInstallmentUpdate(PatchModel):
    not_null = ("amount",)

    amount: PositiveMoney | None = None
    due_on: date | None = None
    invoice_line_id: uuid.UUID | None = None


class FeeInstallmentOut(OutModel):
    id: uuid.UUID
    matter_id: uuid.UUID
    amount: Decimal
    due_on: date | None
    invoice_line_id: uuid.UUID | None
    invoice_id: uuid.UUID | None = None
    invoice_number: str | None = None
    paid: Decimal = Decimal("0.00")
    remaining: Decimal = Decimal("0.00")
    payment_status: PaymentStatus = PaymentStatus.unpaid
    overdue: bool = False
    created_at: datetime
    updated_at: datetime


class AllocationIn(InModel):
    """Exactly one target. invoice_id spreads the amount over that invoice's lines in order.
    Without an amount, as much as possible is allocated (what is owed, at most what is left)."""
    invoice_line_id: uuid.UUID | None = None
    fee_installment_id: uuid.UUID | None = None
    invoice_id: uuid.UUID | None = None
    amount: PositiveMoney | None = None

    @model_validator(mode="after")
    def exactly_one_target(self):
        targets = [self.invoice_line_id, self.fee_installment_id, self.invoice_id]
        if sum(t is not None for t in targets) != 1:
            raise ValueError("Give exactly one of invoice_line_id, fee_installment_id or invoice_id")
        return self


class AllocationOut(OutModel):
    id: uuid.UUID
    receipt_id: uuid.UUID
    invoice_line_id: uuid.UUID | None
    fee_installment_id: uuid.UUID | None
    amount: Decimal
    invoice_id: uuid.UUID | None = None
    invoice_number: str | None = None
    matter_id: uuid.UUID | None = None
    description: str | None = None
    created_at: datetime


class ReceiptCreate(InModel):
    client_id: uuid.UUID
    amount: PositiveMoney
    received_on: date | None = None
    method: PaymentMethod = PaymentMethod.cash
    reference: str | None = Field(default=None, max_length=100)
    receipt_attachment_id: uuid.UUID | None = None
    received_by_id: uuid.UUID | None = None
    allocations: list[AllocationIn] = Field(default=[], max_length=100)


class ReceiptUpdate(PatchModel):
    not_null = ("amount", "received_on", "method")

    amount: PositiveMoney | None = None
    received_on: date | None = None
    method: PaymentMethod | None = None
    reference: str | None = Field(default=None, max_length=100)
    receipt_attachment_id: uuid.UUID | None = None
    received_by_id: uuid.UUID | None = None


class VoidIn(InModel):
    reason: str | None = Field(default=None, max_length=1000)


class ReceiptOut(OutModel):
    id: uuid.UUID
    client_id: uuid.UUID
    client_name: str | None = None
    amount: Decimal
    received_on: date
    method: PaymentMethod
    reference: str | None
    receipt_attachment_id: uuid.UUID | None
    received_by_id: uuid.UUID | None
    received_by_name: str | None = None
    entry_status: ReceiptEntryStatus
    allocated: Decimal = Decimal("0.00")
    unallocated: Decimal = Decimal("0.00")
    allocations: list[AllocationOut] = []
    created_at: datetime
    updated_at: datetime


class ClientFinance(OutModel):
    agreed_fees: Decimal
    invoiced: Decimal
    invoice_paid: Decimal
    invoice_due: Decimal
    installments_total: Decimal
    installments_paid: Decimal
    received: Decimal
    unallocated: Decimal


class MatterFinance(OutModel):
    agreed_fee: Decimal | None
    fee_paid: Decimal
    installments_total: Decimal
    installments_paid: Decimal
    invoiced: Decimal
    invoice_paid: Decimal
    invoice_due: Decimal
    expenses: Decimal
    paid_fees: Decimal
