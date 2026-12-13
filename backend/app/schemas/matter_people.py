import uuid
from datetime import datetime

from app.models.matter import MatterStatus, MatterType
from app.models.shared import LawyerRole
from app.schemas.common import InModel, OutModel


class PersonRef(OutModel):
    id: uuid.UUID
    name: str


class MatterClientCreate(InModel):
    client_id: uuid.UUID
    is_principal: bool = False


class MatterClientOut(OutModel):
    id: uuid.UUID
    client_id: uuid.UUID
    client_name: str
    is_principal: bool
    created_at: datetime


class MatterLawyerCreate(InModel):
    user_id: uuid.UUID
    role: LawyerRole


class MatterLawyerUpdate(InModel):
    role: LawyerRole


class MatterLawyerOut(OutModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_name: str
    role: LawyerRole
    created_at: datetime


class ClientMatterOut(OutModel):
    id: uuid.UUID
    type: MatterType
    title: str
    internal_no: str
    status: MatterStatus
    archived_at: datetime | None
    is_principal: bool
