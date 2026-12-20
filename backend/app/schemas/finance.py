import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from app.models.finance import InvoiceLineKind, InvoiceStatus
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
