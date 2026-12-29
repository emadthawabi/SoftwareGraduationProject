import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.models.office import OfficeStatus, UserRole
from app.schemas.user import Password


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class MeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    role: UserRole
    must_change_password: bool
    office_name: str | None = None
    office_status: OfficeStatus | None = None
    office_ends_on: date | None = None
    read_only: bool = False


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password
