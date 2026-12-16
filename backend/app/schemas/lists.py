import uuid

from pydantic import Field

from app.models.lists import ListKind
from app.schemas.common import InModel, OutModel

ListName = Field(min_length=1, max_length=100)


class ListItemCreate(InModel):
    kind: ListKind
    name: str = ListName


class ListItemUpdate(InModel):
    name: str = ListName


class ListItemOut(OutModel):
    id: uuid.UUID
    kind: ListKind
    name: str
