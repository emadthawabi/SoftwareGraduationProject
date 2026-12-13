"""Calculated summaries of a file's tasks, procedures, required items and paid fees."""
import uuid
from collections.abc import Iterable
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.shared import (
    Expense,
    ExpenseKind,
    Procedure,
    RequiredItem,
    RequiredItemStatus,
    Task,
    TaskKind,
    TaskStatus,
)
from app.services.execs import money


def next_tasks(db: Session, office_id: uuid.UUID, matter_ids: Iterable[uuid.UUID],
               kind: TaskKind) -> dict[uuid.UUID, dict]:
    """The pending task of this kind due soonest, per file."""
    ids = list(matter_ids)
    if not ids:
        return {}
    rows = db.scalars(
        select(Task)
        .where(Task.office_id == office_id, Task.matter_id.in_(ids), Task.deleted_at.is_(None),
               Task.kind == kind, Task.status == TaskStatus.pending)
        .order_by(Task.due_on.is_(None), Task.due_on, Task.created_at, Task.id)
    ).all()
    result: dict[uuid.UUID, dict] = {}
    for task in rows:
        result.setdefault(task.matter_id, {"id": task.id, "text": task.text, "due_on": task.due_on})
    return result


def last_procedures(db: Session, office_id: uuid.UUID, matter_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """The latest procedure done (آخر إجراء تم), per file."""
    ids = list(matter_ids)
    if not ids:
        return {}
    rows = db.scalars(
        select(Procedure)
        .where(Procedure.office_id == office_id, Procedure.matter_id.in_(ids), Procedure.deleted_at.is_(None))
        .order_by(Procedure.done_on.desc(), Procedure.created_at.desc(), Procedure.id)
    ).all()
    result: dict[uuid.UUID, dict] = {}
    for procedure in rows:
        result.setdefault(procedure.matter_id, {"id": procedure.id, "text": procedure.text,
                                                "done_on": procedure.done_on})
    return result


def task_counts(db: Session, office_id: uuid.UUID, matter_ids: Iterable[uuid.UUID],
                today: date) -> dict[uuid.UUID, dict]:
    """tasks_done, tasks_total and overdue_tasks per file."""
    ids = list(matter_ids)
    result = {i: {"tasks_done": 0, "tasks_total": 0, "overdue_tasks": 0} for i in ids}
    if not ids:
        return result
    done = Task.status == TaskStatus.done
    overdue = (Task.status == TaskStatus.pending) & (Task.due_on < today)
    rows = db.execute(
        select(Task.matter_id, func.count(), func.sum(case((done, 1), else_=0)),
               func.sum(case((overdue, 1), else_=0)))
        .where(Task.office_id == office_id, Task.matter_id.in_(ids), Task.deleted_at.is_(None))
        .group_by(Task.matter_id)
    ).all()
    for matter_id, total, done_count, overdue_count in rows:
        result[matter_id] = {"tasks_done": int(done_count or 0), "tasks_total": int(total),
                             "overdue_tasks": int(overdue_count or 0)}
    return result


def required_counts(db: Session, office_id: uuid.UUID, matter_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """papers_received and papers_total (required items) per file."""
    ids = list(matter_ids)
    result = {i: {"papers_received": 0, "papers_total": 0} for i in ids}
    if not ids:
        return result
    received = RequiredItem.status == RequiredItemStatus.received
    rows = db.execute(
        select(RequiredItem.matter_id, func.count(), func.sum(case((received, 1), else_=0)))
        .where(RequiredItem.office_id == office_id, RequiredItem.matter_id.in_(ids),
               RequiredItem.deleted_at.is_(None))
        .group_by(RequiredItem.matter_id)
    ).all()
    for matter_id, total, received_count in rows:
        result[matter_id] = {"papers_received": int(received_count or 0), "papers_total": int(total)}
    return result


def paid_fee_totals(db: Session, office_id: uuid.UUID, matter_ids: Iterable[uuid.UUID]) -> dict:
    """Total of expenses of kind paid_fee (الرسوم المدفوعة) per file."""
    ids = list(matter_ids)
    result = {i: money(0) for i in ids}
    if not ids:
        return result
    rows = db.execute(
        select(Expense.matter_id, func.sum(Expense.amount))
        .where(Expense.office_id == office_id, Expense.matter_id.in_(ids), Expense.deleted_at.is_(None),
               Expense.kind == ExpenseKind.paid_fee)
        .group_by(Expense.matter_id)
    ).all()
    for matter_id, total in rows:
        result[matter_id] = money(total)
    return result
