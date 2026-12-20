import enum
import uuid

from app.schemas.common import OutModel


class SearchType(str, enum.Enum):
    case = "case"                # قضية
    client = "client"            # عميل
    enforcement = "enforcement"  # ملف تنفيذي
    office = "office"            # ملف مكتب
    invoice = "invoice"          # فاتورة


class SearchResult(OutModel):
    type: SearchType
    id: uuid.UUID
    title: str
    subtitle: str | None = None
    kind: str | None = None      # office files: general / company / land
    status: str | None = None    # files: open / on_hold / closed; invoices: draft / issued / cancelled
    archived: bool = False
