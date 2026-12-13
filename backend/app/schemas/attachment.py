import uuid
from datetime import datetime

from pydantic import Field

from app.models.matter import MatterType
from app.schemas.common import OutModel, PatchModel


class AttachmentUpdate(PatchModel):
    not_null = ("name",)

    name: str | None = Field(default=None, min_length=1, max_length=255)
    category_id: uuid.UUID | None = None


class AttachmentOut(OutModel):
    id: uuid.UUID
    matter_id: uuid.UUID | None
    client_id: uuid.UUID | None
    name: str
    mime_type: str
    size_bytes: int
    sha256: str
    category_id: uuid.UUID | None
    category_name: str | None = None
    created_by: uuid.UUID | None
    uploaded_by_name: str | None = None
    created_at: datetime
    updated_at: datetime


class AttachmentRow(AttachmentOut):
    matter_type: MatterType | None = None
    matter_title: str | None = None
    client_name: str | None = None
