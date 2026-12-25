"""Arabic labels of the fixed lists, so the frontend never hard-codes them."""
from fastapi import APIRouter, Depends

from app.core.labels import LABELS
from app.core.security import AuthContext, require_password_changed
from app.schemas.meta import MetaOut

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("", response_model=MetaOut)
def get_meta(auth: AuthContext = Depends(require_password_changed)):
    enums = {
        name: [{"value": value, "label": label} for value, label in members.items()]
        for name, members in LABELS.items()
    }
    return {"enums": enums}
