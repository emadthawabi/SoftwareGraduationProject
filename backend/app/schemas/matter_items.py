import uuid
from datetime import date, datetime

from pydantic import Field

from app.models.matter import MatterType
from app.models.office import UserRole
from app.models.shared import RequiredItemStatus, TaskKind, TaskStatus
from app.schemas.common import InModel, OutModel, PatchModel

ItemText = Field(min_length=1, max_length=10000)


class ProcedureCreate(InModel):
    text: str = ItemText
    done_on: date
    stage_id: uuid.UUID | None = None


class ProcedureUpdate(PatchModel):
    not_null = ("text", "done_on")

    text: str | None = Field(default=None, min_length=1, max_length=10000)
    done_on: date | None = None
    stage_id: uuid.UUID | None = None


class ProcedureOut(OutModel):
    id: uuid.UUID
    matter_id: uuid.UUID
    stage_id: uuid.UUID | None
    text: str
    done_on: date
    created_at: datetime
    updated_at: datetime


class RequiredCreate(InModel):
    text: str = ItemText
    due_on: date | None = None
    status: RequiredItemStatus = RequiredItemStatus.pending
    received_on: date | None = None
    attachment_id: uuid.UUID | None = None


class RequiredUpdate(PatchModel):
    not_null = ("text", "status")

    text: str | None = Field(default=None, min_length=1, max_length=10000)
    due_on: date | None = None
    status: RequiredItemStatus | None = None
    received_on: date | None = None
    attachment_id: uuid.UUID | None = None


class RequiredOut(OutModel):
    id: uuid.UUID
    matter_id: uuid.UUID
    text: str
    due_on: date | None
    status: RequiredItemStatus
    received_on: date | None
    attachment_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class TaskCreate(InModel):
    text: str = ItemText
    kind: TaskKind = TaskKind.work
    assignee_id: uuid.UUID | None = None
    due_on: date | None = None
    status: TaskStatus = TaskStatus.pending
    done_on: date | None = None
    attachment_id: uuid.UUID | None = None


class TaskUpdate(PatchModel):
    not_null = ("text", "kind", "status")

    text: str | None = Field(default=None, min_length=1, max_length=10000)
    kind: TaskKind | None = None
    assignee_id: uuid.UUID | None = None
    due_on: date | None = None
    status: TaskStatus | None = None
    done_on: date | None = None
    attachment_id: uuid.UUID | None = None


class TaskOut(OutModel):
    id: uuid.UUID
    matter_id: uuid.UUID
    text: str
    kind: TaskKind
    assignee_id: uuid.UUID | None
    due_on: date | None
    status: TaskStatus
    done_on: date | None
    attachment_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class TaskRow(TaskOut):
    matter_type: MatterType
    matter_title: str
    internal_no: str


class TaskDoneOut(OutModel):
    task: TaskOut
    procedure: ProcedureOut


class WorkloadRow(OutModel):
    user_id: uuid.UUID
    name: str
    role: UserRole
    open_tasks: int
    overdue_tasks: int
