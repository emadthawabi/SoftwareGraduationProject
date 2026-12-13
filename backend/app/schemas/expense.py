import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from app.models.matter import MatterType
from app.models.shared import ExpenseKind
from app.schemas.common import InModel, OutModel, PatchModel, PositiveMoney

Description = Field(min_length=1, max_length=300)


class ExpenseFields(InModel):
    description: str = Description
    amount: PositiveMoney
    spent_on: date | None = None
    kind: ExpenseKind = ExpenseKind.expense
    category_id: uuid.UUID | None = None
    voucher_attachment_id: uuid.UUID | None = None


class ExpenseCreate(ExpenseFields):
    matter_id: uuid.UUID | None = None


class ExpenseUpdate(PatchModel):
    not_null = ("description", "amount", "spent_on", "kind")

    description: str | None = Field(default=None, min_length=1, max_length=300)
    amount: PositiveMoney | None = None
    spent_on: date | None = None
    kind: ExpenseKind | None = None
    category_id: uuid.UUID | None = None
    voucher_attachment_id: uuid.UUID | None = None


class ExpenseOut(OutModel):
    id: uuid.UUID
    matter_id: uuid.UUID | None
    kind: ExpenseKind
    category_id: uuid.UUID | None
    category_name: str | None = None
    description: str
    amount: Decimal
    spent_on: date
    voucher_attachment_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class ExpenseRow(ExpenseOut):
    matter_type: MatterType | None = None
    matter_title: str | None = None
    internal_no: str | None = None


class ExpenseSummary(OutModel):
    office_total: Decimal
    office_this_month: Decimal
    matters_total: Decimal
    matters_this_month: Decimal
    this_month: Decimal
    total: Decimal
