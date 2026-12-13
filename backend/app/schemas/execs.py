import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from app.models.finance import PaymentMethod
from app.models.matter import MatterStatus
from app.schemas.common import InModel, LongText, Money, OutModel, PatchModel, PositiveMoney
from app.schemas.matter_people import PersonRef

MATTER_FIELDS = {"title", "internal_no", "status", "opened_on", "closed_on", "close_reason", "agreed_fee", "notes"}
EXEC_FIELDS = {"exec_no", "original_case_no", "department", "bond", "original_case_id", "value"}
DEFAULT_DEPARTMENT = "دائرة تنفيذ نابلس"


class ExecCreate(InModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    internal_no: str = Field(min_length=1, max_length=50)
    status: MatterStatus = MatterStatus.open
    opened_on: date | None = None
    closed_on: date | None = None
    close_reason: LongText | None = None
    agreed_fee: Money | None = None
    notes: LongText | None = None
    exec_no: str = Field(min_length=1, max_length=50)
    original_case_no: str | None = Field(default=None, max_length=50)
    department: str | None = Field(default=DEFAULT_DEPARTMENT, max_length=200)
    bond: LongText | None = None
    original_case_id: uuid.UUID | None = None
    value: Money | None = None
    client_id: uuid.UUID | None = None
    lawyer_id: uuid.UUID | None = None
    debtor_name: str | None = Field(default=None, min_length=1, max_length=200)


class ExecUpdate(PatchModel):
    not_null = ("title", "internal_no", "status", "exec_no")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    internal_no: str | None = Field(default=None, min_length=1, max_length=50)
    status: MatterStatus | None = None
    opened_on: date | None = None
    closed_on: date | None = None
    close_reason: LongText | None = None
    agreed_fee: Money | None = None
    notes: LongText | None = None
    exec_no: str | None = Field(default=None, min_length=1, max_length=50)
    original_case_no: str | None = Field(default=None, max_length=50)
    department: str | None = Field(default=None, max_length=200)
    bond: LongText | None = None
    original_case_id: uuid.UUID | None = None
    value: Money | None = None


class NextRequest(OutModel):
    id: uuid.UUID
    text: str
    due_on: date | None


class LastProcedure(OutModel):
    id: uuid.UUID
    text: str
    done_on: date


class ExecOut(OutModel):
    id: uuid.UUID
    title: str
    internal_no: str
    status: MatterStatus
    opened_on: date | None
    closed_on: date | None
    close_reason: str | None
    agreed_fee: Decimal | None
    currency: str
    archived_at: datetime | None
    notes: str | None
    exec_no: str | None
    original_case_no: str | None
    department: str | None
    bond: str | None
    original_case_id: uuid.UUID | None
    value: Decimal | None
    collected: Decimal = Decimal("0.00")
    handed_over: Decimal = Decimal("0.00")
    not_handed_over: Decimal = Decimal("0.00")
    remaining: Decimal | None = None
    principal_client: PersonRef | None = None
    principal_lawyer: PersonRef | None = None
    debtors: list[PersonRef] = []
    next_request: NextRequest | None = None
    last_procedure: LastProcedure | None = None
    created_at: datetime
    updated_at: datetime


class ExecSummary(OutModel):
    value_total: Decimal
    collected: Decimal
    handed_over: Decimal
    not_handed_over: Decimal


class DebtorCreate(InModel):
    name: str = Field(min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    notes: LongText | None = None


class DebtorUpdate(PatchModel):
    not_null = ("name",)

    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    notes: LongText | None = None


class DebtorOut(OutModel):
    id: uuid.UUID
    exec_id: uuid.UUID
    name: str
    address: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class PaymentCreate(InModel):
    amount: PositiveMoney
    paid_on: date | None = None
    notes: LongText | None = None
    receipt_attachment_id: uuid.UUID | None = None


class PaymentUpdate(PatchModel):
    not_null = ("amount", "paid_on")

    amount: PositiveMoney | None = None
    paid_on: date | None = None
    notes: LongText | None = None
    receipt_attachment_id: uuid.UUID | None = None


class PaymentOut(OutModel):
    id: uuid.UUID
    exec_id: uuid.UUID
    amount: Decimal
    paid_on: date
    notes: str | None
    receipt_attachment_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class DisbursementCreate(InModel):
    client_id: uuid.UUID | None = None
    amount: PositiveMoney
    handed_on: date | None = None
    method: PaymentMethod | None = None
    handled_by_id: uuid.UUID | None = None
    notes: LongText | None = None
    receipt_attachment_id: uuid.UUID | None = None


class DisbursementUpdate(PatchModel):
    not_null = ("client_id", "amount", "handed_on")

    client_id: uuid.UUID | None = None
    amount: PositiveMoney | None = None
    handed_on: date | None = None
    method: PaymentMethod | None = None
    handled_by_id: uuid.UUID | None = None
    notes: LongText | None = None
    receipt_attachment_id: uuid.UUID | None = None


class DisbursementOut(OutModel):
    id: uuid.UUID
    exec_id: uuid.UUID
    client_id: uuid.UUID
    client_name: str | None = None
    amount: Decimal
    handed_on: date
    method: PaymentMethod | None
    handled_by_id: uuid.UUID | None
    handled_by_name: str | None = None
    notes: str | None
    receipt_attachment_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
