"""Calculated values of enforcement files. Nothing here is stored."""
import uuid
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.execution import ExecDebtor, ExecDisbursement, ExecPayment
from app.models.shared import Procedure, Task, TaskKind, TaskStatus

CENTS = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENTS)


def sums(db: Session, model: Any, office_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    rows = db.execute(
        select(model.exec_id, func.sum(model.amount))
        .where(model.office_id == office_id, model.exec_id.in_(ids), model.deleted_at.is_(None))
        .group_by(model.exec_id)
    ).all()
    return {exec_id: money(total) for exec_id, total in rows}


def money_totals(db: Session, office_id: uuid.UUID, exec_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """collected (المقبوض), handed_over (المسلَّم) and not_handed_over (غير المسلَّم) per file."""
    ids = list(exec_ids)
    if not ids:
        return {}
    collected = sums(db, ExecPayment, office_id, ids)
    handed = sums(db, ExecDisbursement, office_id, ids)
    result = {}
    for i in ids:
        c, h = collected.get(i, ZERO), handed.get(i, ZERO)
        result[i] = {"collected": c, "handed_over": h, "not_handed_over": c - h}
    return result


def remaining(value: Decimal | None, collected: Decimal) -> Decimal | None:
    """What the debtor still owes (المتبقي). Empty when the file has no money value."""
    if value is None:
        return None
    return max(ZERO, money(value) - collected)


def debtor_names(db: Session, office_id: uuid.UUID, exec_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[dict]]:
    ids = list(exec_ids)
    result: dict[uuid.UUID, list[dict]] = {i: [] for i in ids}
    if not ids:
        return result
    rows = db.execute(
        select(ExecDebtor.exec_id, ExecDebtor.id, ExecDebtor.name)
        .where(ExecDebtor.office_id == office_id, ExecDebtor.exec_id.in_(ids), ExecDebtor.deleted_at.is_(None))
        .order_by(ExecDebtor.created_at, ExecDebtor.id)
    ).all()
    for exec_id, debtor_id, name in rows:
        result[exec_id].append({"id": debtor_id, "name": name})
    return result


def next_requests(db: Session, office_id: uuid.UUID, matter_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """The pending request task due soonest (الطلب الذي يجب تقديمه)."""
    ids = list(matter_ids)
    if not ids:
        return {}
    rows = db.scalars(
        select(Task)
        .where(Task.office_id == office_id, Task.matter_id.in_(ids), Task.deleted_at.is_(None),
               Task.kind == TaskKind.request, Task.status == TaskStatus.pending)
        .order_by(Task.due_on.is_(None), Task.due_on, Task.created_at, Task.id)
    ).all()
    result: dict[uuid.UUID, dict] = {}
    for task in rows:
        result.setdefault(task.matter_id, {"id": task.id, "text": task.text, "due_on": task.due_on})
    return result


def last_procedures(db: Session, office_id: uuid.UUID, matter_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """The latest procedure done (آخر إجراء تم)."""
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
