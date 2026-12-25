"""لوحة التحكم: one call with everything the dashboard shows. Nothing here is stored."""
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.cases import list_cases
from app.api.common import Page, office_today, utcnow
from app.api.deadlines import due_on as deadline_due_on
from app.api.execs import exec_summary
from app.api.expenses import expense_summary
from app.api.finance_summary import issued_invoices
from app.api.sessions import When, calendar, visible_sessions
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import CourtSession, Deadline, DeadlineStatus, SessionStatus
from app.models.client import Client
from app.models.execution import Exec
from app.models.finance import FeeInstallment
from app.models.matter import Matter, MatterStatus, MatterType
from app.models.office import User
from app.models.office_file import OfficeFile
from app.models.shared import RequiredItem, RequiredItemStatus, Task, TaskKind, TaskStatus
from app.schemas.dashboard import AttentionKind, DashboardOut, NavCounts
from app.services.execs import ZERO, money, money_totals
from app.services.finance import fee_paid_by_matter, installment_paid

router = APIRouter(tags=["dashboard"])

SOON = 3        # days: tasks and required items
THIS_WEEK = 7   # days: requests, next actions, legal deadlines, sessions
ATTENTION_LIMIT = 50


def live_files(auth: AuthContext) -> tuple[Any, ...]:
    """Files that need work: not deleted, not archived, not closed."""
    return (Matter.office_id == auth.office_id, Matter.deleted_at.is_(None), Matter.archived_at.is_(None),
            Matter.status != MatterStatus.closed)


def item(kind: AttentionKind, item_id, text: str, matter: Matter, **extra: Any) -> dict[str, Any]:
    return {"kind": kind, "item_id": item_id, "text": text, "due_on": None, "matter_id": matter.id,
            "matter_type": matter.type, "matter_title": matter.title, "internal_no": matter.internal_no, **extra}


def task_items(db: Session, auth: AuthContext, today) -> list[dict]:
    rows = db.execute(
        select(Task, Matter, User.name)
        .join(Matter, Matter.id == Task.matter_id)
        .outerjoin(User, User.id == Task.assignee_id)
        .where(*live_files(auth), Task.deleted_at.is_(None), Task.status == TaskStatus.pending,
               Task.due_on.is_not(None),
               ((Task.kind == TaskKind.work) & (Task.due_on <= today + timedelta(days=SOON)))
               | ((Task.kind != TaskKind.work) & (Task.due_on <= today + timedelta(days=THIS_WEEK))))
    ).all()
    kinds = {TaskKind.work: AttentionKind.task, TaskKind.request: AttentionKind.request,
             TaskKind.upcoming_procedure: AttentionKind.upcoming_procedure}
    return [item(kinds[task.kind], task.id, task.text, matter, due_on=task.due_on,
                 assignee_id=task.assignee_id, assignee_name=name) for task, matter, name in rows]


def required_items(db: Session, auth: AuthContext, today) -> list[dict]:
    rows = db.execute(
        select(RequiredItem, Matter).join(Matter, Matter.id == RequiredItem.matter_id)
        .where(*live_files(auth), RequiredItem.deleted_at.is_(None),
               RequiredItem.status == RequiredItemStatus.pending,
               RequiredItem.due_on <= today + timedelta(days=SOON))
    ).all()
    return [item(AttentionKind.required, r.id, r.text, matter, due_on=r.due_on) for r, matter in rows]


def deadline_items(db: Session, auth: AuthContext, today) -> list[dict]:
    rows = db.execute(
        select(Deadline, Matter, deadline_due_on).join(Matter, Matter.id == Deadline.matter_id)
        .where(*live_files(auth), Deadline.deleted_at.is_(None), Deadline.status != DeadlineStatus.closed,
               deadline_due_on <= today + timedelta(days=THIS_WEEK))
    ).all()
    return [item(AttentionKind.deadline, d.id, d.trigger_event or d.kind.value, matter, due_on=due)
            for d, matter, due in rows]


def installment_items(db: Session, auth: AuthContext, today) -> list[dict]:
    rows = db.execute(
        select(FeeInstallment, Matter).join(Matter, Matter.id == FeeInstallment.matter_id)
        .where(*live_files(auth), FeeInstallment.deleted_at.is_(None), FeeInstallment.due_on < today)
    ).all()
    paid = installment_paid(db, auth.office_id, [i for i, _ in rows])
    return [item(AttentionKind.installment, i.id, "قسط أتعاب متأخر", matter, due_on=i.due_on,
                 amount=money(i.amount) - paid[i.id])
            for i, matter in rows if paid[i.id] < money(i.amount)]


def handover_items(db: Session, auth: AuthContext) -> list[dict]:
    matters = {m.id: m for m in db.scalars(
        select(Matter).join(Exec, Exec.id == Matter.id)
        .where(Matter.office_id == auth.office_id, Matter.deleted_at.is_(None), Matter.archived_at.is_(None),
               Exec.deleted_at.is_(None)))}
    totals = money_totals(db, auth.office_id, list(matters))
    return [item(AttentionKind.handover, matter_id, "مقبوض ولم يُسلَّم للموكل", matters[matter_id],
                 amount=t["not_handed_over"])
            for matter_id, t in totals.items() if t["not_handed_over"] > 0]


def attention(db: Session, auth: AuthContext) -> list[dict]:
    today = office_today()
    items = [*task_items(db, auth, today), *required_items(db, auth, today), *deadline_items(db, auth, today),
             *installment_items(db, auth, today), *handover_items(db, auth)]
    items.sort(key=lambda i: (i["due_on"] is None, i["due_on"] or today, i["matter_title"], str(i["item_id"])))
    return items[:ATTENTION_LIMIT]


def open_files(db: Session, auth: AuthContext, type_: MatterType) -> int:
    return db.scalar(select(func.count()).select_from(Matter).where(
        Matter.office_id == auth.office_id, Matter.type == type_, Matter.deleted_at.is_(None),
        Matter.archived_at.is_(None), Matter.status == MatterStatus.open))


def client_count(db: Session, auth: AuthContext) -> int:
    return db.scalar(select(func.count()).select_from(Client).where(
        Client.office_id == auth.office_id, Client.deleted_at.is_(None)))


def sessions_this_week(db: Session, auth: AuthContext) -> tuple[int, datetime | None]:
    """How many sessions are scheduled in the next 7 days, and when the nearest one is."""
    now = utcnow()
    week = (visible_sessions(auth)
            .where(CourtSession.status == SessionStatus.scheduled, CourtSession.scheduled_at >= now,
                   CourtSession.scheduled_at < now + timedelta(days=THIS_WEEK))
            .with_only_columns(func.count(), func.min(CourtSession.scheduled_at)))
    count, nearest = db.execute(week).one()
    return count, nearest


def cards(db: Session, auth: AuthContext) -> dict[str, Any]:
    today = office_today()
    sessions_count, nearest = sessions_this_week(db, auth)
    overdue = db.scalar(
        select(func.count()).select_from(Task).join(Matter, Matter.id == Task.matter_id)
        .where(*live_files(auth), Task.deleted_at.is_(None), Task.status == TaskStatus.pending,
               Task.due_on < today))
    return {"open_cases": open_files(db, auth, MatterType.case), "clients": client_count(db, auth), "sessions_next_7_days": sessions_count,
            "nearest_session_at": nearest, "overdue_tasks": overdue,
            "fees_due": issued_invoices(db, auth)["invoice_due"],
            "exec_not_handed_over": exec_summary(auth=auth, db=db)["not_handed_over"]}


def money_summary(db: Session, auth: AuthContext) -> dict[str, Any]:
    invoices = issued_invoices(db, auth)
    office_files = db.execute(
        select(Matter.id, Matter.agreed_fee).join(OfficeFile, OfficeFile.id == Matter.id)
        .where(Matter.office_id == auth.office_id, Matter.deleted_at.is_(None), OfficeFile.deleted_at.is_(None),
               Matter.agreed_fee.is_not(None))
    ).all()
    paid = fee_paid_by_matter(db, auth.office_id, [i for i, _ in office_files])
    uncollected = sum((max(ZERO, money(fee) - paid[i]) for i, fee in office_files), ZERO)
    return {"invoiced": invoices["invoiced"], "collected": invoices["invoice_paid"],
            "expenses_this_month": expense_summary(auth=auth, db=db)["this_month"],
            "office_fees_uncollected": money(uncollected)}


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return {
        "cards": cards(db, auth),
        "attention": attention(db, auth),
        "latest_cases": list_cases(page=Page(q=None, limit=4, offset=0), status_filter=None, case_type=None,
                                   archived=False, lawyer_id=None, client_id=None, auth=auth, db=db),
        "upcoming_sessions": calendar(when=When.upcoming, date_from=None, date_to=None,
                                      status_filter=SessionStatus.scheduled, attending_lawyer_id=None,
                                      page=Page(q=None, limit=5, offset=0), auth=auth, db=db),
        "money": money_summary(db, auth),
    }


@router.get("/nav-counts", response_model=NavCounts)
def nav_counts(
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    """The numbers next to the sidebar links."""
    return {
        "open_cases": open_files(db, auth, MatterType.case),
        "sessions_next_7_days": sessions_this_week(db, auth)[0],
        "open_execs": open_files(db, auth, MatterType.enforcement),
        "open_office_files": open_files(db, auth, MatterType.office),
        "clients": client_count(db, auth),
    }
