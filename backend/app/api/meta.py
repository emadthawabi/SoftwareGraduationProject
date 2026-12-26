"""Arabic labels of the fixed lists, the audit tables and every database field, so the frontend
never hard-codes them."""
from fastapi import APIRouter, Depends

from app import models  # noqa: F401  (registers every table on Base.metadata)
from app.core.field_labels import FIELD_LABELS
from app.core.labels import LABELS
from app.core.security import AuthContext, require_password_changed
from app.db.base import Base
from app.schemas.audit import TABLE_LABELS
from app.schemas.meta import MetaOut

router = APIRouter(prefix="/meta", tags=["meta"])


def enum_name(column) -> str | None:
    """The LABELS key for the column's values, or None when it is not a fixed list."""
    enum_class = getattr(column.type, "enum_class", None)
    if enum_class is None or enum_class.__name__ not in LABELS:
        return None
    return enum_class.__name__


# Built once: the tables do not change while the program runs.
FIELDS = {
    table.name: {
        column.name: {"label": FIELD_LABELS[table.name][column.name], "enum": enum_name(column)}
        for column in table.columns
    }
    for table in Base.metadata.tables.values()
}


@router.get("", response_model=MetaOut)
def get_meta(auth: AuthContext = Depends(require_password_changed)):
    enums = {
        name: [{"value": value, "label": label} for value, label in members.items()]
        for name, members in LABELS.items()
    }
    audit_tables = [{"value": name, "label": label} for name, label in TABLE_LABELS.items()]
    return {"enums": enums, "audit_tables": audit_tables, "fields": FIELDS}
