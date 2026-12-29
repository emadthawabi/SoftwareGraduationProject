import uuid
from datetime import date, datetime, timezone
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, field_validator

from app.models.case import Court, JudgmentKind, SessionStatus, StageLevel
from app.schemas.common import FIRST_DAY, LAST_DAY, Day, InModel, LongText, OutModel, PatchModel


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def in_range(value: datetime) -> datetime:
    """Checked before the change to UTC, which fails at the ends of the calendar."""
    if not FIRST_DAY.year <= value.year <= LAST_DAY.year:
        raise ValueError(f"The year must be between {FIRST_DAY.year} and {LAST_DAY.year}")
    return value


# a moment somebody types in
Moment = Annotated[AwareDatetime, AfterValidator(in_range)]


class SessionCreate(InModel):
    scheduled_at: Moment
    status: SessionStatus = SessionStatus.scheduled
    attending_lawyer_id: uuid.UUID | None = None
    substituting_for_id: uuid.UUID | None = None
    previous_session_id: uuid.UUID | None = None
    notes: LongText | None = None
    postponement_reason: LongText | None = None
    decision: LongText | None = None
    minutes_attachment_id: uuid.UUID | None = None

    _utc = field_validator("scheduled_at")(as_utc)


class SessionUpdate(PatchModel):
    not_null = ("scheduled_at", "status")

    scheduled_at: Moment | None = None
    status: SessionStatus | None = None
    attending_lawyer_id: uuid.UUID | None = None
    substituting_for_id: uuid.UUID | None = None
    previous_session_id: uuid.UUID | None = None
    notes: LongText | None = None
    postponement_reason: LongText | None = None
    decision: LongText | None = None
    minutes_attachment_id: uuid.UUID | None = None

    _utc = field_validator("scheduled_at")(as_utc)


class SessionOut(OutModel):
    id: uuid.UUID
    stage_id: uuid.UUID
    scheduled_at: datetime
    status: SessionStatus
    attending_lawyer_id: uuid.UUID | None
    substituting_for_id: uuid.UUID | None
    previous_session_id: uuid.UUID | None
    notes: str | None
    postponement_reason: str | None
    decision: str | None
    minutes_attachment_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime

    _utc = field_validator("scheduled_at")(as_utc)


class CalendarRow(SessionOut):
    case_id: uuid.UUID
    case_title: str
    internal_no: str
    stage_level: StageLevel
    court: Court | None
    case_no: str | None


class SessionSummary(OutModel):
    id: uuid.UUID
    scheduled_at: datetime
    stage_id: uuid.UUID
    court: Court | None

    _utc = field_validator("scheduled_at")(as_utc)


class JudgmentCreate(InModel):
    kind: JudgmentKind
    issued_on: Day
    result: LongText | None = None
    notified_on: Day | None = None
    copy_attachment_id: uuid.UUID | None = None


class JudgmentUpdate(PatchModel):
    not_null = ("kind", "issued_on")

    kind: JudgmentKind | None = None
    issued_on: Day | None = None
    result: LongText | None = None
    notified_on: Day | None = None
    copy_attachment_id: uuid.UUID | None = None


class JudgmentOut(OutModel):
    id: uuid.UUID
    stage_id: uuid.UUID
    kind: JudgmentKind
    issued_on: date
    result: str | None
    notified_on: date | None
    copy_attachment_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
