"""A new office with its first admin: used by the command line and by the owner pages."""
import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.audit import AuditAction
from app.models.office import Office, OfficeStatus, User, UserRole
from app.services.audit import snapshot, write_audit
from app.services.default_lists import add_default_lists


def add_admin_user(db: Session, office_id: uuid.UUID, name: str, email: str, password: str,
                   must_change_password: bool) -> User:
    user = User(id=uuid.uuid4(), office_id=office_id, name=name, email=email, role=UserRole.admin,
                password_hash=hash_password(password), must_change_password=must_change_password)
    db.add(user)
    db.flush()
    write_audit(db, office_id=office_id, user_id=None, table_name="users", record_id=user.id,
                action=AuditAction.create, after=snapshot(user))
    return user


def make_office(name: str, status: OfficeStatus = OfficeStatus.active, ends_on: date | None = None,
               phone: str | None = None) -> Office:
    return Office(id=uuid.uuid4(), name=name, status=status, ends_on=ends_on, phone=phone)


def fill_new_office(db: Session, office: Office, name: str, email: str, password: str,
                    must_change_password: bool) -> User:
    user = add_admin_user(db, office.id, name, email, password, must_change_password)
    add_default_lists(db, office.id)
    return user
