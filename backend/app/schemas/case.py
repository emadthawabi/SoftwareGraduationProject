import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from app.models.case import CaseType, FeesPayer
from app.models.matter import MatterStatus
from app.schemas.common import InModel, LongText, Money, OutModel, PatchModel
from app.schemas.matter_people import PersonRef
from app.schemas.session import SessionSummary
from app.schemas.stage import StageSummary

MATTER_FIELDS = {"title", "internal_no", "status", "opened_on", "closed_on", "close_reason", "agreed_fee", "notes"}
CASE_FIELDS = {"case_type", "filed_on", "claim_value", "estimated_fees", "fees_payer"}


class CaseCreate(InModel):
    title: str = Field(min_length=1, max_length=300)
    internal_no: str = Field(min_length=1, max_length=50)
    status: MatterStatus = MatterStatus.open
    opened_on: date | None = None
    closed_on: date | None = None
    close_reason: LongText | None = None
    agreed_fee: Money | None = None
    notes: LongText | None = None
    case_type: CaseType | None = None
    filed_on: date | None = None
    claim_value: Money | None = None
    estimated_fees: Money | None = None
    fees_payer: FeesPayer | None = None
    client_id: uuid.UUID | None = None
    lawyer_id: uuid.UUID | None = None


class CaseUpdate(PatchModel):
    not_null = ("title", "internal_no", "status")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    internal_no: str | None = Field(default=None, min_length=1, max_length=50)
    status: MatterStatus | None = None
    opened_on: date | None = None
    closed_on: date | None = None
    close_reason: LongText | None = None
    agreed_fee: Money | None = None
    notes: LongText | None = None
    case_type: CaseType | None = None
    filed_on: date | None = None
    claim_value: Money | None = None
    estimated_fees: Money | None = None
    fees_payer: FeesPayer | None = None


class CaseOut(OutModel):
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
    case_type: CaseType | None
    filed_on: date | None
    claim_value: Decimal | None
    estimated_fees: Decimal | None
    fees_payer: FeesPayer | None
    current_stage: StageSummary | None = None
    next_session: SessionSummary | None = None
    principal_client: PersonRef | None = None
    principal_lawyer: PersonRef | None = None
    opponents: list[PersonRef] = []
    created_at: datetime
    updated_at: datetime
