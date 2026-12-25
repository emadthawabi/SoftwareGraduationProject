import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import Field

from app.models.client import ClientType
from app.schemas.common import EMAIL_PATTERN, InModel, LongText, OutModel, PatchModel


class ClientCreate(InModel):
    type: ClientType
    name: str = Field(min_length=1, max_length=200)
    national_id: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200, pattern=EMAIL_PATTERN)
    address: str | None = Field(default=None, max_length=300)
    notes: LongText | None = None


class ClientUpdate(PatchModel):
    not_null = ("type", "name")

    type: ClientType | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    national_id: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200, pattern=EMAIL_PATTERN)
    address: str | None = Field(default=None, max_length=300)
    notes: LongText | None = None


class ClientOut(OutModel):
    id: uuid.UUID
    type: ClientType
    name: str
    national_id: str | None
    phone: str | None
    email: str | None
    address: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ClientRow(ClientOut):
    """A row of the clients list, with the client's totals."""
    cases: int = 0
    agreed_fees: Decimal = Decimal("0.00")
    invoice_due: Decimal = Decimal("0.00")
