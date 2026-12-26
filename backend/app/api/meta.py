"""Arabic labels of the fixed lists and of the audit tables, so the frontend never hard-codes them."""
from fastapi import APIRouter, Depends

from app.core.labels import LABELS
from app.core.security import AuthContext, require_password_changed
from app.schemas.audit import TABLE_LABELS
from app.schemas.meta import MetaOut

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("", response_model=MetaOut)
def get_meta(auth: AuthContext = Depends(require_password_changed)):
    enums = {
        name: [{"value": value, "label": label} for value, label in members.items()]
        for name, members in LABELS.items()
    }
    audit_tables = [{"value": name, "label": label} for name, label in TABLE_LABELS.items()]
    return {"enums": enums, "audit_tables": audit_tables}
