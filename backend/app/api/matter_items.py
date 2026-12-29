import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.api.common import (
    Page,
    apply_changes,
    check_attachment,
    check_lawyer,
    get_or_404,
    load_matter,
    page_params,
    soft_delete,
    office_today,
    unprocessable,
)
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import Stage
from app.models.matter import Matter, MatterStatus
from app.models.office import User
from app.models.shared import Procedure, RequiredItem, RequiredItemStatus, Task, TaskKind, TaskStatus
from app.schemas.matter_items import (
    ProcedureCreate,
    ProcedureOut,
    ProcedureUpdate,
    RequiredCreate,
    RequiredOut,
    RequiredUpdate,
    TaskCreate,
    TaskDoneOut,
    TaskOut,
    TaskRow,
    TaskUpdate,
    WorkloadRow,
)
from app.services.audit import audit_create, audit_update, snapshot

router = APIRouter(tags=["matter items"])


def load_item(db: Session, auth: AuthContext, model: Any, item_id: uuid.UUID, detail: str) -> Any:
    item = get_or_404(db, auth, model, item_id, detail)
    load_matter(db, auth, item.matter_id)
    return item


def stamp_tick(item: Any, done: bool, date_field: str) -> None:
    if not done:
        setattr(item, date_field, None)
    elif getattr(item, date_field) is None:
        setattr(item, date_field, office_today())


def check_stage(db: Session, auth: AuthContext, procedure: Procedure) -> None:
    if procedure.stage_id is None:
        return
    found = db.scalar(select(Stage.id).where(
        Stage.id == procedure.stage_id,
        Stage.case_id == procedure.matter_id,
        Stage.office_id == auth.office_id,
        Stage.deleted_at.is_(None),
    ))
    if found is None:
        raise unprocessable("stage_id must be a stage of this case")


def create_item(db: Session, auth: AuthContext, item: Any) -> Any:
    db.add(item)
    audit_create(db, auth, item)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, auth: AuthContext, item: Any, before: dict[str, Any]) -> Any:
    audit_update(db, auth, item, before)
    db.commit()
    db.refresh(item)
    return item


def new_item(model: Any, auth: AuthContext, matter_id: uuid.UUID, data: dict[str, Any]) -> Any:
    return model(id=uuid.uuid4(), matter_id=matter_id, office_id=auth.office_id,
                 created_by=auth.user_id, updated_by=auth.user_id, **data)


@router.get("/matters/{matter_id}/procedures", response_model=list[ProcedureOut])
def list_procedures(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    return db.scalars(
        select(Procedure)
        .where(Procedure.matter_id == matter_id, Procedure.office_id == auth.office_id,
               Procedure.deleted_at.is_(None))
        .order_by(Procedure.done_on, Procedure.created_at, Procedure.id)
    ).all()


@router.post("/matters/{matter_id}/procedures", response_model=ProcedureOut, status_code=status.HTTP_201_CREATED)
def create_procedure(
    matter_id: uuid.UUID,
    body: ProcedureCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    procedure = new_item(Procedure, auth, matter_id, body.model_dump())
    check_stage(db, auth, procedure)
    return create_item(db, auth, procedure)


@router.get("/procedures/{item_id}", response_model=ProcedureOut)
def get_procedure(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_item(db, auth, Procedure, item_id, "Procedure not found")


@router.patch("/procedures/{item_id}", response_model=ProcedureOut)
def update_procedure(
    item_id: uuid.UUID,
    body: ProcedureUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    procedure = load_item(db, auth, Procedure, item_id, "Procedure not found")
    before = snapshot(procedure)
    changes = body.model_dump(exclude_unset=True)
    # the checks query the database; without this SQLAlchemy would write the unchecked ids first (a 500)
    with db.no_autoflush:
        apply_changes(procedure, changes, auth)
        if "stage_id" in changes:
            check_stage(db, auth, procedure)
    return update_item(db, auth, procedure, before)


@router.delete("/procedures/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_procedure(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_item(db, auth, Procedure, item_id, "Procedure not found"))
    db.commit()


@router.get("/matters/{matter_id}/required", response_model=list[RequiredOut])
def list_required(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    return db.scalars(
        select(RequiredItem)
        .where(RequiredItem.matter_id == matter_id, RequiredItem.office_id == auth.office_id,
               RequiredItem.deleted_at.is_(None))
        .order_by(RequiredItem.status == RequiredItemStatus.received, RequiredItem.due_on.is_(None),
                  RequiredItem.due_on, RequiredItem.created_at, RequiredItem.id)
    ).all()


@router.post("/matters/{matter_id}/required", response_model=RequiredOut, status_code=status.HTTP_201_CREATED)
def create_required(
    matter_id: uuid.UUID,
    body: RequiredCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    item = new_item(RequiredItem, auth, matter_id, body.model_dump())
    check_attachment(db, auth, item.attachment_id, matter_id, "attachment_id")
    stamp_tick(item, item.status == RequiredItemStatus.received, "received_on")
    return create_item(db, auth, item)


@router.get("/required/{item_id}", response_model=RequiredOut)
def get_required(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_item(db, auth, RequiredItem, item_id, "Required item not found")


@router.patch("/required/{item_id}", response_model=RequiredOut)
def update_required(
    item_id: uuid.UUID,
    body: RequiredUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    item = load_item(db, auth, RequiredItem, item_id, "Required item not found")
    before = snapshot(item)
    changes = body.model_dump(exclude_unset=True)
    # the checks query the database; without this SQLAlchemy would write the unchecked ids first (a 500)
    with db.no_autoflush:
        apply_changes(item, changes, auth)
        if "attachment_id" in changes:
            check_attachment(db, auth, item.attachment_id, item.matter_id, "attachment_id")
    stamp_tick(item, item.status == RequiredItemStatus.received, "received_on")
    return update_item(db, auth, item, before)


@router.delete("/required/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_required(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_item(db, auth, RequiredItem, item_id, "Required item not found"))
    db.commit()


def task_order():
    return (Task.status == TaskStatus.done, Task.due_on.is_(None), Task.due_on, Task.created_at, Task.id)


@router.get("/tasks", response_model=list[TaskRow])
def list_office_tasks(
    overdue: bool = False,
    assignee_id: uuid.UUID | None = None,
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    kind: TaskKind | None = None,
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = (
        select(Task, Matter)
        .join(Matter, Matter.id == Task.matter_id)
        .where(Task.office_id == auth.office_id, Task.deleted_at.is_(None), Matter.deleted_at.is_(None))
    )
    if overdue:
        query = query.where(Task.status == TaskStatus.pending, Task.due_on < office_today())
    if assignee_id is not None:
        query = query.where(Task.assignee_id == assignee_id)
    if status_filter is not None:
        query = query.where(Task.status == status_filter)
    if kind is not None:
        query = query.where(Task.kind == kind)
    query = query.order_by(*task_order()).limit(page.limit).offset(page.offset)
    rows = []
    for task, matter in db.execute(query).all():
        data = TaskOut.model_validate(task).model_dump()
        data.update(matter_type=matter.type, matter_title=matter.title, internal_no=matter.internal_no)
        rows.append(data)
    return rows


@router.get("/tasks/workload", response_model=list[WorkloadRow])
def task_workload(
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    """Open and overdue tasks per active user, on files that are not closed, archived or deleted."""
    overdue = case((Task.due_on < office_today(), 1), else_=0)
    counts = db.execute(
        select(Task.assignee_id, func.count(), func.sum(overdue))
        .join(Matter, Matter.id == Task.matter_id)
        .where(Task.office_id == auth.office_id, Task.deleted_at.is_(None), Task.status == TaskStatus.pending,
               Task.assignee_id.is_not(None), Matter.deleted_at.is_(None), Matter.archived_at.is_(None),
               Matter.status != MatterStatus.closed)
        .group_by(Task.assignee_id)
    ).all()
    by_user = {user_id: (total, int(late or 0)) for user_id, total, late in counts}
    users = db.scalars(select(User).where(User.office_id == auth.office_id, User.is_active.is_(True),
                                          User.deleted_at.is_(None)).order_by(User.name, User.id)).all()
    return [{"user_id": u.id, "name": u.name, "role": u.role, "open_tasks": by_user.get(u.id, (0, 0))[0],
             "overdue_tasks": by_user.get(u.id, (0, 0))[1]} for u in users]


@router.get("/matters/{matter_id}/tasks", response_model=list[TaskOut])
def list_tasks(
    matter_id: uuid.UUID,
    kind: TaskKind | None = None,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    query = select(Task).where(Task.matter_id == matter_id, Task.office_id == auth.office_id,
                               Task.deleted_at.is_(None))
    if kind is not None:
        query = query.where(Task.kind == kind)
    return db.scalars(query.order_by(*task_order())).all()


@router.post("/matters/{matter_id}/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    matter_id: uuid.UUID,
    body: TaskCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    task = new_item(Task, auth, matter_id, body.model_dump())
    check_attachment(db, auth, task.attachment_id, matter_id, "attachment_id")
    if task.assignee_id is not None:
        check_lawyer(db, auth, task.assignee_id, "assignee_id")
    stamp_tick(task, task.status == TaskStatus.done, "done_on")
    return create_item(db, auth, task)


@router.get("/tasks/{item_id}", response_model=TaskOut)
def get_task(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_item(db, auth, Task, item_id, "Task not found")


@router.patch("/tasks/{item_id}", response_model=TaskOut)
def update_task(
    item_id: uuid.UUID,
    body: TaskUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    task = load_item(db, auth, Task, item_id, "Task not found")
    before = snapshot(task)
    changes = body.model_dump(exclude_unset=True)
    # the checks query the database; without this SQLAlchemy would write the unchecked ids first (a 500)
    with db.no_autoflush:
        apply_changes(task, changes, auth)
        if changes.get("assignee_id") is not None:
            check_lawyer(db, auth, task.assignee_id, "assignee_id")
        if "attachment_id" in changes:
            check_attachment(db, auth, task.attachment_id, task.matter_id, "attachment_id")
    stamp_tick(task, task.status == TaskStatus.done, "done_on")
    return update_item(db, auth, task, before)


@router.post("/tasks/{item_id}/done-as-procedure", response_model=TaskDoneOut)
def complete_as_procedure(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    """Tick the task done today and record a procedure with the same text, in one step."""
    task = load_item(db, auth, Task, item_id, "Task not found")
    if task.status == TaskStatus.done:
        raise HTTPException(status.HTTP_409_CONFLICT, "Task is already done")
    before = snapshot(task)
    apply_changes(task, {"status": TaskStatus.done, "done_on": office_today()}, auth)
    audit_update(db, auth, task, before)
    procedure = new_item(Procedure, auth, task.matter_id, {"text": task.text, "done_on": task.done_on})
    db.add(procedure)
    audit_create(db, auth, procedure)
    db.commit()
    db.refresh(task)
    db.refresh(procedure)
    return {"task": task, "procedure": procedure}


@router.delete("/tasks/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_item(db, auth, Task, item_id, "Task not found"))
    db.commit()
