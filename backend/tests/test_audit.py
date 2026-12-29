import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.security import AuthContext
from app.db.session import owner_engine as engine
from app.models.audit import AuditAction, AuditLog
from app.models.matter import Matter, MatterType
from app.models.office import Office, User, UserRole
from app.services.audit import audit_archive, audit_create, audit_delete, audit_update, snapshot
from tests.conftest import reset_tables

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def auth(seed):
    admin = seed["admin"]
    return AuthContext(user_id=admin.id, office_id=admin.office_id, role=UserRole.admin,
                       session_id=uuid.uuid4(), must_change_password=False)


@pytest.fixture
def matter(db_session, auth):
    row = Matter(office_id=auth.office_id, type=MatterType.case, title="نزاع ميراث", internal_no="م-1",
                 opened_on=date(2026, 1, 15), agreed_fee=Decimal("1500.50"))
    db_session.add(row)
    db_session.flush()
    return row


def audit_rows(db, record_id):
    return db.scalars(select(AuditLog).where(AuditLog.record_id == record_id).order_by(AuditLog.at)).all()


def test_snapshot_turns_values_into_plain_text(matter):
    data = snapshot(matter)
    assert data["id"] == str(matter.id)
    assert data["opened_on"] == "2026-01-15"
    assert data["agreed_fee"] == "1500.50"
    assert data["type"] == "case"
    assert data["status"] == "open"


def test_snapshot_never_contains_password_hash(db_session, seed):
    assert "password_hash" not in snapshot(db_session.get(User, seed["admin"].id))


def test_audit_create_records_full_row(db_session, auth, matter):
    audit_create(db_session, auth, matter)
    [row] = audit_rows(db_session, matter.id)
    assert row.action == AuditAction.create
    assert row.table_name == "matters"
    assert row.office_id == auth.office_id
    assert row.user_id == auth.user_id
    assert row.before is None
    assert row.after["title"] == "نزاع ميراث"


def test_audit_update_records_only_changed_fields(db_session, auth, matter):
    before = snapshot(matter)
    matter.title = "عنوان جديد"
    matter.updated_by = auth.user_id
    assert audit_update(db_session, auth, matter, before) is True
    [row] = audit_rows(db_session, matter.id)
    assert row.action == AuditAction.update
    assert row.before == {"title": "نزاع ميراث"}
    assert row.after == {"title": "عنوان جديد"}


def test_audit_update_without_changes_writes_nothing(db_session, auth, matter):
    before = snapshot(matter)
    matter.title = "نزاع ميراث"
    assert audit_update(db_session, auth, matter, before) is False
    assert audit_rows(db_session, matter.id) == []


def test_audit_update_extra_is_always_recorded(db_session, auth, seed):
    user = db_session.get(User, seed["lawyer"].id)
    before = snapshot(user)
    user.password_hash = "changed"
    assert audit_update(db_session, auth, user, before, extra={"password_reset": True}) is True
    [row] = audit_rows(db_session, user.id)
    assert row.after == {"password_reset": True}
    assert "password_hash" not in row.before


def test_audit_archive_uses_archive_action(db_session, auth, matter):
    before = snapshot(matter)
    matter.archived_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    assert audit_archive(db_session, auth, matter, before) is True
    [row] = audit_rows(db_session, matter.id)
    assert row.action == AuditAction.archive
    assert row.before == {"archived_at": None}
    assert set(row.after) == {"archived_at"}


def test_audit_delete_keeps_full_row_before(db_session, auth, matter):
    before = snapshot(matter)
    matter.deleted_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    audit_delete(db_session, auth, matter, before)
    [row] = audit_rows(db_session, matter.id)
    assert row.action == AuditAction.delete
    assert row.before["title"] == "نزاع ميراث"
    assert row.before["deleted_at"] is None
    assert set(row.after) == {"deleted_at"}


def test_audit_rows_cannot_be_changed_or_deleted_after_migration():
    reset_tables()
    cfg = Config(str(BACKEND / "alembic.ini"))
    command.upgrade(cfg, "head")
    try:
        now = datetime.now(timezone.utc)
        with Session(engine) as db:
            office = Office(name="مكتب", created_at=now, updated_at=now)
            db.add(office)
            db.flush()
            row = AuditLog(office_id=office.id, table_name="offices", record_id=office.id,
                           action=AuditAction.create, at=now)
            db.add(row)
            db.commit()
            row_id = row.id

            with pytest.raises(DBAPIError):
                db.execute(update(AuditLog).where(AuditLog.id == row_id).values(table_name="x"))
            db.rollback()

            with pytest.raises(DBAPIError):
                db.execute(delete(AuditLog).where(AuditLog.id == row_id))
            db.rollback()

        command.downgrade(cfg, "0001")
        with Session(engine) as db:
            db.execute(update(AuditLog).where(AuditLog.id == row_id).values(table_name="x"))
            db.rollback()
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")
        reset_tables()
