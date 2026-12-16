import uuid
from datetime import date, datetime

from pydantic import Field

from app.models.case import Court, StageLevel, StageStatus
from app.schemas.common import InModel, LongText, OutModel, PatchModel


class OpponentCreate(InModel):
    name: str = Field(min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    notes: LongText | None = None


class OpponentUpdate(PatchModel):
    not_null = ("name",)

    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    notes: LongText | None = None


class OpponentOut(OutModel):
    id: uuid.UUID
    case_id: uuid.UUID
    name: str
    address: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class StageCreate(InModel):
    level: StageLevel
    court: Court | None = None
    case_no: str | None = Field(default=None, max_length=50)
    started_on: date | None = None
    ended_on: date | None = None
    status: StageStatus = StageStatus.ongoing
    previous_stage_id: uuid.UUID | None = None


class StageUpdate(PatchModel):
    not_null = ("level", "status")

    level: StageLevel | None = None
    court: Court | None = None
    case_no: str | None = Field(default=None, max_length=50)
    started_on: date | None = None
    ended_on: date | None = None
    status: StageStatus | None = None
    previous_stage_id: uuid.UUID | None = None


class StageOut(OutModel):
    id: uuid.UUID
    case_id: uuid.UUID
    level: StageLevel
    court: Court | None
    case_no: str | None
    started_on: date | None
    ended_on: date | None
    status: StageStatus
    previous_stage_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class StageSummary(OutModel):
    id: uuid.UUID
    level: StageLevel
    court: Court | None
    case_no: str | None
    started_on: date | None
