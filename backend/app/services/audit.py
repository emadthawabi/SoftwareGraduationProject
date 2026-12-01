import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.models.audit import AuditAction, AuditLog

NEVER_LOGGED = {"password_hash"}


def _json_value(value: Any) -> Any:
    if isinstance(value, (uuid.UUID, Decimal)):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, enum.Enum):
        return value.value
    return value


def snapshot(obj: Any) -> dict[str, Any]:
    return {
        attr.key: _json_value(getattr(obj, attr.key))
        for attr in inspect(obj).mapper.column_attrs
        if attr.key not in NEVER_LOGGED
    }


def write_audit(
    db: Session,
    *,
    office_id: uuid.UUID,
    user_id: uuid.UUID | None,
    table_name: str,
    record_id: uuid.UUID,
    action: AuditAction,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    db.add(AuditLog(
        office_id=office_id,
        user_id=user_id,
        table_name=table_name,
        record_id=record_id,
        action=action,
        before=before,
        after=after,
    ))
