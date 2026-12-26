import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from app.models.matter import MatterStatus
from app.models.office_file import CompanyLegalStatus, OfficeFileKind
from app.schemas.common import InModel, LongText, Money, OutModel, PatchModel
from app.schemas.execs import NextRequest
from app.schemas.matter_people import PersonRef

MATTER_FIELDS = {"title", "internal_no", "status", "opened_on", "closed_on", "close_reason", "agreed_fee", "notes"}
OFILE_FIELDS = {"classification"}
COMPANY_FIELDS = {"company_name", "registration_no", "company_type", "registered_on", "registrar", "legal_status"}
LAND_FIELDS = {"parcel_no", "basin_no", "area_name", "size", "procedure_type", "registry_office"}


class CompanyIn(PatchModel):
    not_null = ("company_name",)

    company_name: str | None = Field(default=None, min_length=1, max_length=200)
    registration_no: str | None = Field(default=None, max_length=50)
    company_type: str | None = Field(default=None, max_length=100)
    registered_on: date | None = None
    registrar: str | None = Field(default=None, max_length=200)
    legal_status: CompanyLegalStatus | None = None


class LandIn(PatchModel):
    parcel_no: str | None = Field(default=None, max_length=50)
    basin_no: str | None = Field(default=None, max_length=50)
    area_name: str | None = Field(default=None, max_length=200)
    size: Money | None = Field(default=None, description="Square metres")
    procedure_type: str | None = Field(default=None, max_length=100)
    registry_office: str | None = Field(default=None, max_length=200)


class OfficeFileCreate(InModel):
    title: str = Field(min_length=1, max_length=300)
    internal_no: str = Field(min_length=1, max_length=50)
    kind: OfficeFileKind = OfficeFileKind.general
    status: MatterStatus = MatterStatus.open
    opened_on: date | None = None
    closed_on: date | None = None
    close_reason: LongText | None = None
    agreed_fee: Money | None = None
    notes: LongText | None = None
    classification: str | None = Field(default=None, max_length=100)
    client_id: uuid.UUID | None = None
    lawyer_id: uuid.UUID | None = None
    company: CompanyIn | None = None
    land: LandIn | None = None


class OfficeFileUpdate(PatchModel):
    not_null = ("title", "internal_no", "status", "company", "land")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    internal_no: str | None = Field(default=None, min_length=1, max_length=50)
    kind: OfficeFileKind | None = None
    status: MatterStatus | None = None
    opened_on: date | None = None
    closed_on: date | None = None
    close_reason: LongText | None = None
    agreed_fee: Money | None = None
    notes: LongText | None = None
    classification: str | None = Field(default=None, max_length=100)
    company: CompanyIn | None = None
    land: LandIn | None = None


class CompanyOut(OutModel):
    company_name: str
    registration_no: str | None
    company_type: str | None
    registered_on: date | None
    registrar: str | None
    legal_status: CompanyLegalStatus | None


class LandOut(OutModel):
    parcel_no: str | None
    basin_no: str | None
    area_name: str | None
    size: Decimal | None
    procedure_type: str | None
    registry_office: str | None


class OfficeFileOut(OutModel):
    id: uuid.UUID
    title: str
    internal_no: str
    kind: OfficeFileKind
    status: MatterStatus
    opened_on: date | None
    closed_on: date | None
    close_reason: str | None
    agreed_fee: Decimal | None
    currency: str
    archived_at: datetime | None
    notes: str | None
    classification: str | None
    company: CompanyOut | None = None
    land: LandOut | None = None
    principal_client: PersonRef | None = None
    principal_lawyer: PersonRef | None = None
    next_action: NextRequest | None = None
    tasks_done: int = 0
    tasks_total: int = 0
    overdue_tasks: int = 0
    papers_received: int = 0
    papers_total: int = 0
    paid_fees: Decimal = Decimal("0.00")
    fee_paid: Decimal = Decimal("0.00")
    created_at: datetime
    updated_at: datetime
