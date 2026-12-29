"""Arabic labels of every fixed list: enum class name -> value -> label. GET /api/meta sends
them to the frontend. A new enum member needs a label here (tests/test_meta.py checks)."""

LABELS: dict[str, dict[str, str]] = {
    "AuditAction": {
        "create": "إضافة",
        "update": "تعديل",
        "delete": "حذف",
        "archive": "أرشفة",
        "login_success": "دخول ناجح",
        "login_failure": "دخول فاشل",
        "logout": "تسجيل خروج",
        "token_reuse": "إعادة استخدام رمز دخول",
    },
    "CaseType": {
        "personal_status": "أحوال شخصية",
        "real_estate": "عقاري",
        "labour": "عمالي",
        "commercial": "تجاري",
    },
    "FeesPayer": {
        "office": "المكتب",
        "client": "الموكل",
    },
    "StageLevel": {
        "first_instance": "ابتدائي",
        "appeal": "استئناف",
        "cassation": "نقض",
    },
    "Court": {
        "nablus_first_instance": "محكمة بداية نابلس",
        "court_of_appeal": "محكمة الاستئناف",
        "labour_court": "محكمة العمل",
        "nablus_commercial": "محكمة نابلس التجارية",
    },
    "StageStatus": {
        "ongoing": "جارية",
        "ended": "منتهية",
    },
    "SessionStatus": {
        "scheduled": "مجدولة",
        "held": "عقدت",
        "postponed": "مؤجلة",
        "cancelled": "ملغاة",
    },
    "JudgmentKind": {
        "judgment": "حكم",
        "decision": "قرار",
    },
    "DeadlineKind": {
        "challenge": "طعن",
        "appeal": "استئناف",
        "cassation": "نقض",
        "other": "غيره",
    },
    "DeadlineStatus": {
        "calculated": "محسوب (بانتظار التحقق)",
        "verified": "معتمد",
        "closed": "منتهٍ",
    },
    "ClientType": {
        "individual": "فرد",
        "company": "شركة",
    },
    "PaymentMethod": {
        "cash": "نقدًا",
        "cheque": "شيك",
        "transfer": "تحويل",
    },
    "InvoiceStatus": {
        "draft": "مسودة",
        "issued": "صادرة",
        "cancelled": "ملغاة",
    },
    "InvoiceLineKind": {
        "fees": "أتعاب",
        "court_fees": "رسوم",
        "expenses": "مصاريف",
    },
    "ReceiptEntryStatus": {
        "posted": "مقيّد",
        "voided": "ملغى",
    },
    "ListKind": {
        "attachment_category": "تصنيف مرفقات",
        "expense_category": "نوع مصروف",
    },
    "MatterType": {
        "case": "قضية",
        "enforcement": "ملف تنفيذي",
        "office": "ملف مكتب",
    },
    "MatterStatus": {
        "open": "جارية",
        "on_hold": "معلقة",
        "closed": "مغلقة",
    },
    "OfficeStatus": {
        "trial": "تجربة",
        "active": "فعّال",
        "read_only": "قراءة فقط",
        "suspended": "موقوف",
    },
    "UserRole": {
        "admin": "أدمن",
        "lawyer": "محامي",
        "secretary": "سكرتير",
    },
    "OfficeFileKind": {
        "general": "عام",
        "company": "شركة",
        "land": "أرض",
    },
    "CompanyLegalStatus": {
        "being_formed": "قيد التأسيس",
        "registered": "مسجلة",
        "in_liquidation": "قيد التصفية",
    },
    "LawyerRole": {
        "principal": "رئيسي",
        "assistant": "مساعد",
    },
    "RequiredItemStatus": {
        "pending": "لم يتم",
        "received": "تم الاستلام",
    },
    "TaskKind": {
        "work": "عمل",
        "request": "طلب",
        "upcoming_procedure": "إجراء قادم",
    },
    "TaskStatus": {
        "pending": "لم يتم",
        "done": "تم",
    },
    "ExpenseKind": {
        "expense": "مصروف",
        "paid_fee": "رسم مدفوع",
    },
    "PaymentStatus": {
        "unpaid": "غير مسدّدة",
        "partial": "مسدّدة جزئياً",
        "paid": "مسدّدة",
    },
    "AttentionKind": {
        "task": "مهمة",
        "request": "طلب يجب تقديمه",
        "upcoming_procedure": "إجراء قادم",
        "required": "مطلوب تقديمه",
        "deadline": "موعد قانوني",
        "installment": "قسط أتعاب متأخر",
        "handover": "مقبوض لم يُسلَّم",
    },
    "SearchType": {
        "case": "قضية",
        "client": "عميل",
        "enforcement": "ملف تنفيذي",
        "office": "ملف مكتب",
        "invoice": "فاتورة",
    },
}
