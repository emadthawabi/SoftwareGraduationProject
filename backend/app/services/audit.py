import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.security import AuthContext
from app.models.audit import AuditAction, AuditLog

NEVER_LOGGED = {"password_hash"}
NOT_A_CHANGE = {"updated_at", "updated_by"}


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


def changes(before: dict[str, Any], obj: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    now = snapshot(obj)
    keys = [k for k in now if k not in NOT_A_CHANGE and before.get(k) != now[k]]
    return {k: before.get(k) for k in keys}, {k: now[k] for k in keys}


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
        # Stamped here, not by the database: rows of one transaction would all share now()
        # and could not be shown in the order they happened.
        at=datetime.now(timezone.utc),
        user_id=user_id,
        table_name=table_name,
        record_id=record_id,
        action=action,
        before=before,
        after=after,
    ))


def _write(db: Session, auth: AuthContext, obj: Any, action: AuditAction,
           before: dict[str, Any] | None, after: dict[str, Any] | None) -> None:
    write_audit(db, office_id=auth.office_id, user_id=auth.user_id, table_name=obj.__tablename__,
                record_id=obj.id, action=action, before=before, after=after)


def audit_create(db: Session, auth: AuthContext, obj: Any) -> None:
    db.flush()
    _write(db, auth, obj, AuditAction.create, None, snapshot(obj))


def audit_update(db: Session, auth: AuthContext, obj: Any, before: dict[str, Any],
                 extra: dict[str, Any] | None = None) -> bool:
    db.flush()
    old, new = changes(before, obj)
    if extra:
        new.update(extra)
    if not new:
        return False
    _write(db, auth, obj, AuditAction.update, old, new)
    return True


def audit_archive(db: Session, auth: AuthContext, obj: Any, before: dict[str, Any]) -> bool:
    db.flush()
    old, new = changes(before, obj)
    if not new:
        return False
    _write(db, auth, obj, AuditAction.archive, old, new)
    return True


def audit_delete(db: Session, auth: AuthContext, obj: Any, before: dict[str, Any]) -> None:
    db.flush()
    _, new = changes(before, obj)
    _write(db, auth, obj, AuditAction.delete, before, new)
