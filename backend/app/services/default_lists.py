"""Default office-editable lists, added to every new office."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditAction
from app.models.lists import ListItem, ListKind
from app.services.audit import snapshot, write_audit

DEFAULT_LISTS: dict[ListKind, tuple[str, ...]] = {
    ListKind.expense_category: (
        "إيجار", "كهرباء وماء", "اتصالات وإنترنت", "قرطاسية ومطبوعات",
        "رواتب وأجور", "صيانة", "ضيافة", "مواصلات", "أخرى",
    ),
    ListKind.attachment_category: (
        "لوائح", "بينات", "محاضر جلسات", "أحكام وقرارات", "وكالات", "سندات", "مراسلات", "أخرى",
    ),
}


def add_default_lists(db: Session, office_id: uuid.UUID, user_id: uuid.UUID | None = None) -> int:
    """Add the missing defaults. A name the office once had (even deleted) is not added again."""
    added = 0
    for kind, names in DEFAULT_LISTS.items():
        existing = set(db.scalars(select(ListItem.name).where(
            ListItem.office_id == office_id, ListItem.kind == kind)))
        for name in names:
            if name in existing:
                continue
            item = ListItem(id=uuid.uuid4(), office_id=office_id, kind=kind, name=name,
                            created_by=user_id, updated_by=user_id)
            db.add(item)
            db.flush()
            write_audit(db, office_id=office_id, user_id=user_id, table_name=ListItem.__tablename__,
                        record_id=item.id, action=AuditAction.create, after=snapshot(item))
            added += 1
    return added
