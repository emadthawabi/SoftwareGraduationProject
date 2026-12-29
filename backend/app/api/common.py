import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import AuthContext
from app.models.matter import Matter
from app.models.shared import Attachment
from app.models.office import User
from app.services.audit import audit_delete, snapshot


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def office_today() -> date:
    return datetime.now(ZoneInfo(settings.office_timezone)).date()


@dataclass(frozen=True)
class Page:
    q: str | None
    limit: int
    offset: int


def page_params(
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=1_000_000),
) -> Page:
    q = q.strip() if q else None
    return Page(q=q or None, limit=limit, offset=offset)


def like(q: str) -> str:
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# Arabic search: these letters count as the same, and diacritics (تشكيل) and tatweel are ignored,
# so "احمد" finds "أحمد" and "مدرسه" finds "مدرسة". Applied to both the text and the search words.
ARABIC_FOLDS = (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ة", "ه"), ("ى", "ي"))
ARABIC_MARKS = tuple(chr(c) for c in range(0x064B, 0x0653)) + ("\u0670", "\u0640")


def fold(text: str) -> str:
    for letter, same in ARABIC_FOLDS:
        text = text.replace(letter, same)
    for mark in ARABIC_MARKS:
        text = text.replace(mark, "")
    return text


def folded(column: Any) -> Any:
    """The same folding as fold(), done by the database (replace() exists in PostgreSQL and SQLite)."""
    for letter, same in ARABIC_FOLDS:
        column = func.replace(column, letter, same)
    for mark in ARABIC_MARKS:
        column = func.replace(column, mark, "")
    return column


def matcher(q: str) -> Callable[[Any], ColumnElement[bool]]:
    """match(column): the column contains q, ignoring case and the Arabic differences above."""
    pattern = like(fold(q))
    return lambda column: folded(column).ilike(pattern, escape="\\")


def get_or_404(db: Session, auth: AuthContext, model: Any, obj_id: uuid.UUID, detail: str = "Not found") -> Any:
    obj = db.scalar(select(model).where(
        model.id == obj_id,
        model.office_id == auth.office_id,
        model.deleted_at.is_(None),
    ))
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail)
    return obj


def load_matter(db: Session, auth: AuthContext, matter_id: uuid.UUID) -> Matter:
    return get_or_404(db, auth, Matter, matter_id, "Matter not found")


def ensure_unique(db: Session, auth: AuthContext, column: Any, value: Any, detail: str,
                  exclude_id: uuid.UUID | None = None) -> None:
    model = column.class_
    query = select(model.id).where(model.office_id == auth.office_id, column == value)
    if exclude_id is not None:
        query = query.where(model.id != exclude_id)
    if db.scalar(query) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail)


def apply_changes(obj: Any, changes: dict[str, Any], auth: AuthContext) -> None:
    for field, value in changes.items():
        setattr(obj, field, value)
    if changes:
        obj.updated_by = auth.user_id


def soft_delete(db: Session, auth: AuthContext, obj: Any) -> None:
    before = snapshot(obj)
    obj.deleted_at = utcnow()
    obj.updated_by = auth.user_id
    audit_delete(db, auth, obj, before)


def unprocessable(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


def check_lawyer(db: Session, auth: AuthContext, user_id: uuid.UUID, field: str) -> None:
    found = db.scalar(select(User.id).where(
        User.id == user_id,
        User.office_id == auth.office_id,
        User.deleted_at.is_(None),
        User.is_active.is_(True),
    ))
    if found is None:
        raise unprocessable(f"{field} must be an active user of this office")


def check_attachment(db: Session, auth: AuthContext, attachment_id: uuid.UUID | None,
                     matter_id: uuid.UUID | None, field: str) -> None:
    """The attachment must be in this office and belong to the same file
    (or, when matter_id is empty, be a general office document)."""
    if attachment_id is None:
        return
    query = select(Attachment.id).where(
        Attachment.id == attachment_id,
        Attachment.office_id == auth.office_id,
        Attachment.deleted_at.is_(None),
    )
    if matter_id is None:
        query = query.where(Attachment.matter_id.is_(None), Attachment.client_id.is_(None))
        detail = f"{field} must be a general office document"
    else:
        query = query.where(Attachment.matter_id == matter_id)
        detail = f"{field} must be an attachment of the same file"
    if db.scalar(query) is None:
        raise unprocessable(detail)
