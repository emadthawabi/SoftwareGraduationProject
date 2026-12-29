import uuid
from datetime import datetime
from typing import Annotated

from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.models.office import UserRole

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128  # LoginIn accepts no more
# Only ones long enough to pass the length rule.
COMMON_PASSWORDS = frozenset({
    "1234567890", "0123456789", "0987654321", "1234567891", "12345678910", "123456789a", "a123456789",
    "123123123123", "1q2w3e4r5t", "1qaz2wsx3edc", "qazwsxedcrfv", "qwertyuiop", "qwerty12345", "qwerty123456",
    "password10", "password12", "password123", "password1234", "passw0rd123", "p@ssw0rd123", "admin12345",
    "admin123456", "welcome123", "iloveyou123", "abcdefghij", "abc1234567",
})

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Password = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)]


def password_problem(password: str, email: str, name: str) -> str | None:
    """Why a new password is refused, or None. The one rule for the API and the command line."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters"
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Password must be at most {MAX_PASSWORD_LENGTH} characters"
    lowered = password.strip().casefold()
    if lowered in COMMON_PASSWORDS or len(set(lowered)) < 2:
        return "Password is too common"
    email = email.strip().casefold()
    if lowered in {email, email.split("@")[0], name.strip().casefold()}:
        return "Password must not be your email or name"
    return None


def require_good_password(password: str, email: str, name: str, field: str) -> None:
    """422 in the same shape as the other field errors."""
    problem = password_problem(password, email, name)
    if problem:
        raise RequestValidationError([{"type": "value_error", "loc": ("body", field), "msg": problem}])


class UserCreate(BaseModel):
    name: Name
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    phone: str | None = Field(default=None, max_length=50)
    role: UserRole
    license_no: str | None = Field(default=None, max_length=50)
    temporary_password: Password

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserUpdate(BaseModel):
    name: Name | None = None
    phone: str | None = Field(default=None, max_length=50)
    role: UserRole | None = None
    license_no: str | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def required_fields_not_null(self):
        for field in ("name", "role"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ResetPasswordIn(BaseModel):
    temporary_password: Password


class DirectoryUser(BaseModel):
    """What every user may know about a colleague, e.g. to assign a lawyer."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    role: UserRole


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    phone: str | None
    role: UserRole
    license_no: str | None
    is_active: bool
    must_change_password: bool
    locked_until: datetime | None
    last_login_at: datetime | None
    created_at: datetime
