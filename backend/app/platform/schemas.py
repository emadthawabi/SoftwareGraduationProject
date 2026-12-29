import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.models.office import OfficeStatus
from app.platform.models import TrialStatus
from app.schemas.common import Day
from app.schemas.user import EMAIL_PATTERN, Name, Password


def text(length: int, shortest: int = 1):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=shortest, max_length=length)]


def lower(value: str) -> str:
    return value.strip().lower()


class TrialRequestIn(BaseModel):
    name: Name
    office_name: Name
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50, pattern=r"^[+0-9٠-٩()\-\s]{7,}$")]
    city: text(100)
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    team_size: Literal["1-3", "4-10", "10+"]
    website: str = Field(default="", max_length=200)  # hidden from people; only programs fill it in

    normalize_email = field_validator("email")(lower)


class OwnerLoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OwnerOut(Out):
    id: uuid.UUID
    name: str
    email: str


class TrialRequestOut(Out):
    id: uuid.UUID
    name: str
    office_name: str
    phone: str
    city: str
    email: str
    team_size: str
    status: TrialStatus
    note: str | None
    office_id: uuid.UUID | None
    created_at: datetime
    decided_at: datetime | None


class NewOfficeIn(BaseModel):
    office_name: Name
    admin_name: Name
    admin_email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    temporary_password: Password
    phone: str | None = Field(default=None, max_length=50)
    status: Literal[OfficeStatus.trial, OfficeStatus.active] = OfficeStatus.trial
    ends_on: Day | None = None

    normalize_email = field_validator("admin_email")(lower)


class RejectIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class OfficeStateIn(BaseModel):
    status: OfficeStatus
    ends_on: Day | None = None


class PlatformOffice(BaseModel):
    id: uuid.UUID
    name: str
    phone: str | None
    status: OfficeStatus
    ends_on: date | None
    read_only: bool
    created_at: datetime
    users: int
    storage_bytes: int
    last_login_at: datetime | None


class LogRow(BaseModel):
    id: uuid.UUID
    at: datetime
    owner_name: str | None
    action: str
    office_id: uuid.UUID | None
    office_name: str | None
    details: dict[str, Any] | None


class PlatformOfficeDetail(PlatformOffice):
    request: TrialRequestOut | None
    log: list[LogRow]
