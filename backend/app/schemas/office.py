import uuid
from datetime import date, datetime

from pydantic import Field

from app.models.office import OfficeStatus
from app.schemas.common import OutModel, PatchModel


class OfficeUpdate(PatchModel):
    not_null = ("name",)

    name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=300)


class OfficeOut(OutModel):
    id: uuid.UUID
    name: str
    phone: str | None
    address: str | None
    status: OfficeStatus
    ends_on: date | None
    created_at: datetime
    updated_at: datetime


