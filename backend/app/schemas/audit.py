import uuid
from datetime import datetime
from typing import Any

from app.models.audit import AuditAction
from app.schemas.common import OutModel

# The Arabic name of each table, as in the models.
TABLE_LABELS = {
    "auth_sessions": "جلسات الدخول", "case_opps": "خصوم القضية", "cases": "القضايا", "clients": "العملاء",
    "comp_details": "تفاصيل ملف الشركة", "deadlines": "المواعيد القانونية", "exec_debtors": "مدينو الملف التنفيذي",
    "exec_disbursements": "تسليم مبالغ التنفيذ", "exec_pay": "دفعات التنفيذ", "execs": "الملفات التنفيذية",
    "fee_inst": "دفعات الأتعاب", "inv_lines": "بنود الفاتورة", "invoices": "الفواتير",
    "judgments": "الأحكام والقرارات", "land_details": "تفاصيل ملف الأرض", "lists": "القوائم",
    "matters": "الملفات القانونية", "offices": "المكاتب", "ofiles": "ملفات المكتب",
    "payment_allocations": "تخصيص المقبوضات", "receipts": "مقبوضات الموكل", "s_attach": "المرفقات",
    "s_clients": "الموكلون", "sessions": "الجلسات", "s_exp": "المصاريف والرسوم", "s_lawyers": "المحامون",
    "s_proc": "الإجراءات", "s_req": "البنود المطلوبة", "stages": "مراحل القضية", "s_tasks": "المهام (خطة العمل)",
    "users": "المستخدمون",
}


class AuditRow(OutModel):
    id: uuid.UUID
    at: datetime
    user_id: uuid.UUID | None
    user_name: str | None = None
    action: AuditAction
    table_name: str
    table_label: str | None = None
    record_id: uuid.UUID
    before: dict[str, Any] | None
    after: dict[str, Any] | None
