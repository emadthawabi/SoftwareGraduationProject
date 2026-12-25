import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from app.models.matter import MatterType
from app.schemas.case import CaseOut
from app.schemas.common import OutModel
from app.schemas.session import CalendarRow


class AttentionKind(str, enum.Enum):
    task = "task"                              # مهمة (خلال 3 أيام أو متأخرة)
    request = "request"                        # طلب يجب تقديمه (خلال 7 أيام)
    upcoming_procedure = "upcoming_procedure"  # إجراء قادم (خلال 7 أيام)
    required = "required"                      # مطلوب تقديمه (خلال 3 أيام)
    deadline = "deadline"                      # موعد قانوني (خلال 7 أيام)
    installment = "installment"                # قسط أتعاب متأخر
    handover = "handover"                      # مقبوض ولم يُسلَّم للموكل


class AttentionItem(OutModel):
    kind: AttentionKind
    item_id: uuid.UUID
    text: str
    due_on: date | None = None
    amount: Decimal | None = None
    matter_id: uuid.UUID
    matter_type: MatterType
    matter_title: str
    internal_no: str
    assignee_id: uuid.UUID | None = None
    assignee_name: str | None = None


class DashboardCards(OutModel):
    open_cases: int
    clients: int
    sessions_next_7_days: int
    nearest_session_at: datetime | None
    overdue_tasks: int
    fees_due: Decimal
    exec_not_handed_over: Decimal


class NavCounts(OutModel):
    open_cases: int
    sessions_next_7_days: int
    open_execs: int
    open_office_files: int
    clients: int


class DashboardMoney(OutModel):
    invoiced: Decimal
    collected: Decimal
    expenses_this_month: Decimal
    office_fees_uncollected: Decimal


class DashboardOut(OutModel):
    cards: DashboardCards
    attention: list[AttentionItem]
    latest_cases: list[CaseOut]
    upcoming_sessions: list[CalendarRow]
    money: DashboardMoney
