import uuid
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import (
    Page,
    apply_changes,
    check_attachment,
    get_or_404,
    like,
    load_matter,
    office_today,
    page_params,
    soft_delete,
    unprocessable,
)
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.lists import ListItem, ListKind
from app.models.matter import Matter
from app.models.shared import Expense, ExpenseKind
from app.schemas.expense import (
    ExpenseCreate,
    ExpenseFields,
    ExpenseOut,
    ExpenseRow,
    ExpenseSummary,
    ExpenseUpdate,
)
from app.services.audit import audit_create, audit_update, snapshot

router = APIRouter(tags=["expenses"])

NOT_FOUND = "Expense not found"


class Scope(str, Enum):
    office = "office"
    matters = "matters"
    all = "all"


def month_range(today: date) -> tuple[date, date]:
    first = today.replace(day=1)
    next_first = (first.replace(year=first.year + 1, month=1) if first.month == 12
                  else first.replace(month=first.month + 1))
    return first, next_first


def visible_conditions(auth: AuthContext) -> tuple[Any, ...]:
    """Expenses of this office that are not deleted and whose file (if any) is not deleted."""
    return (Expense.office_id == auth.office_id, Expense.deleted_at.is_(None),
            Expense.matter_id.is_(None) | Matter.deleted_at.is_(None))


def visible(auth: AuthContext):
    return (
        select(Expense, ListItem.name, Matter)
        .outerjoin(ListItem, ListItem.id == Expense.category_id)
        .outerjoin(Matter, Matter.id == Expense.matter_id)
        .where(*visible_conditions(auth))
    )


def row_out(expense: Expense, category_name: str | None, matter: Matter | None) -> dict[str, Any]:
    data = ExpenseOut.model_validate(expense).model_dump()
    data["category_name"] = category_name
    if matter is not None:
        data.update(matter_type=matter.type, matter_title=matter.title, internal_no=matter.internal_no)
    return data


def newest_first(query):
    return query.order_by(Expense.spent_on.desc(), Expense.created_at.desc(), Expense.id)


def check_category(db: Session, auth: AuthContext, category_id: uuid.UUID | None) -> None:
    if category_id is None:
        return
    found = db.scalar(select(ListItem.id).where(
        ListItem.id == category_id,
        ListItem.office_id == auth.office_id,
        ListItem.kind == ListKind.expense_category,
        ListItem.deleted_at.is_(None),
    ))
    if found is None:
        raise unprocessable("category_id must be an expense category of this office")


def load_expense(db: Session, auth: AuthContext, expense_id: uuid.UUID) -> Expense:
    expense = get_or_404(db, auth, Expense, expense_id, NOT_FOUND)
    if expense.matter_id is not None:
        matter = db.get(Matter, expense.matter_id)
        if matter is None or matter.deleted_at is not None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return expense


def expense_out(db: Session, auth: AuthContext, expense_id: uuid.UUID) -> dict[str, Any]:
    expense, category_name, matter = db.execute(visible(auth).where(Expense.id == expense_id)).one()
    return row_out(expense, category_name, matter)


def add_expense(db: Session, auth: AuthContext, matter_id: uuid.UUID | None, body: ExpenseFields) -> dict[str, Any]:
    if matter_id is not None:
        load_matter(db, auth, matter_id)
    data = body.model_dump(include=set(ExpenseFields.model_fields))
    check_category(db, auth, data["category_id"])
    check_attachment(db, auth, data["voucher_attachment_id"], matter_id, "voucher_attachment_id")
    data["spent_on"] = data["spent_on"] or office_today()
    expense = Expense(id=uuid.uuid4(), office_id=auth.office_id, matter_id=matter_id,
                      created_by=auth.user_id, updated_by=auth.user_id, **data)
    db.add(expense)
    audit_create(db, auth, expense)
    db.commit()
    return expense_out(db, auth, expense.id)


@router.get("/expenses", response_model=list[ExpenseRow])
def list_expenses(
    scope: Scope = Scope.all,
    matter_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    kind: ExpenseKind | None = None,
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = visible(auth)
    if scope == Scope.office:
        query = query.where(Expense.matter_id.is_(None))
    elif scope == Scope.matters:
        query = query.where(Expense.matter_id.is_not(None))
    if matter_id is not None:
        query = query.where(Expense.matter_id == matter_id)
    if category_id is not None:
        query = query.where(Expense.category_id == category_id)
    if kind is not None:
        query = query.where(Expense.kind == kind)
    if date_from is not None:
        query = query.where(Expense.spent_on >= date_from)
    if date_to is not None:
        query = query.where(Expense.spent_on <= date_to)
    if page.q:
        query = query.where(Expense.description.ilike(like(page.q), escape="\\"))
    query = newest_first(query).limit(page.limit).offset(page.offset)
    return [row_out(*row) for row in db.execute(query).all()]


@router.get("/expenses/summary", response_model=ExpenseSummary)
def expense_summary(
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    first, next_first = month_range(office_today())
    in_month = (Expense.spent_on >= first) & (Expense.spent_on < next_first)
    is_office = Expense.matter_id.is_(None)
    total = lambda condition: func.coalesce(func.sum(Expense.amount).filter(condition), 0)
    values = db.execute(
        select(
            total(is_office), total(is_office & in_month),
            total(~is_office), total(~is_office & in_month),
            total(in_month), func.coalesce(func.sum(Expense.amount), 0),
        )
        .select_from(Expense)
        .outerjoin(Matter, Matter.id == Expense.matter_id)
        .where(*visible_conditions(auth))
    ).one()
    names = ("office_total", "office_this_month", "matters_total", "matters_this_month", "this_month", "total")
    return {name: Decimal(str(value)).quantize(Decimal("0.01")) for name, value in zip(names, values)}


@router.post("/expenses", response_model=ExpenseRow, status_code=status.HTTP_201_CREATED)
def create_expense(
    body: ExpenseCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return add_expense(db, auth, body.matter_id, body)


@router.get("/matters/{matter_id}/expenses", response_model=list[ExpenseOut])
def list_matter_expenses(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    rows = db.execute(newest_first(visible(auth).where(Expense.matter_id == matter_id))).all()
    return [row_out(expense, category_name, None) for expense, category_name, _ in rows]


@router.post("/matters/{matter_id}/expenses", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_matter_expense(
    matter_id: uuid.UUID,
    body: ExpenseFields,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return add_expense(db, auth, matter_id, body)


@router.get("/expenses/{expense_id}", response_model=ExpenseRow)
def get_expense(
    expense_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return expense_out(db, auth, load_expense(db, auth, expense_id).id)


@router.patch("/expenses/{expense_id}", response_model=ExpenseRow)
def update_expense(
    expense_id: uuid.UUID,
    body: ExpenseUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    expense = load_expense(db, auth, expense_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("category_id") is not None and changes["category_id"] != expense.category_id:
        check_category(db, auth, changes["category_id"])
    if "voucher_attachment_id" in changes:
        check_attachment(db, auth, changes["voucher_attachment_id"], expense.matter_id, "voucher_attachment_id")
    before = snapshot(expense)
    apply_changes(expense, changes, auth)
    audit_update(db, auth, expense, before)
    db.commit()
    return expense_out(db, auth, expense.id)


@router.delete("/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    expense_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_expense(db, auth, expense_id))
    db.commit()
