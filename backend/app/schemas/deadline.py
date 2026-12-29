import uuid
from datetime import date, datetime

from pydantic import Field, computed_field

from app.models.case import DeadlineKind, DeadlineStatus
from app.schemas.common import Day, InModel, LongText, OutModel, PatchModel


class DeadlineCreate(InModel):
    kind: DeadlineKind
    judgment_id: uuid.UUID | None = None
    affected_party: str | None = Field(default=None, max_length=200)
    trigger_event: str | None = Field(default=None, max_length=300)
    starts_on: Day | None = None
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    legal_basis: LongText | None = None


class DeadlineUpdate(PatchModel):
    not_null = ("kind", "status")

    kind: DeadlineKind | None = None
    judgment_id: uuid.UUID | None = None
    affected_party: str | None = Field(default=None, max_length=200)
    trigger_event: str | None = Field(default=None, max_length=300)
    starts_on: Day | None = None
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    legal_basis: LongText | None = None
    status: DeadlineStatus | None = None


class DeadlineVerify(InModel):
    approved_on: Day
    change_reason: LongText | None = None


class DeadlineOut(OutModel):
    id: uuid.UUID
    matter_id: uuid.UUID
    judgment_id: uuid.UUID | None
    kind: DeadlineKind
    affected_party: str | None
    trigger_event: str | None
    starts_on: date | None
    duration_days: int | None
    legal_basis: str | None
    calculated_on: date | None
    approved_on: date | None
    change_reason: str | None
    verified_by_id: uuid.UUID | None
    status: DeadlineStatus
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def due_on(self) -> date | None:
        return self.approved_on or self.calculated_on


class DeadlineRow(DeadlineOut):
    matter_title: str
    internal_no: str
