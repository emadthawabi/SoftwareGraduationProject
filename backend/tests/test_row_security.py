"""The database itself keeps offices apart, even when the code forgets to filter."""
import uuid

import pytest
from sqlalchemy import func, insert, inspect, select, text, update
from sqlalchemy.exc import IntegrityError, ProgrammingError

import app.models  # noqa: F401
from app.db.base import Base
from app.db.session import APP_ROLE, SessionLocal, engine, office_of_email, owner_engine
from app.models.client import Client, ClientType
from app.models.office import Office, User
from app.models.shared import MatterClient
from app.platform.models import PlatformBase
from tests.test_clients import create as create_client
from tests.test_invoices import file_with_client
from tests.test_receipts import issued_invoice, receive

TABLES = Base.metadata.sorted_tables


@pytest.fixture
def postgres():
    if engine.dialect.name != "postgresql":
        pytest.skip("row-level security exists on PostgreSQL only")


@pytest.fixture
def two_offices(postgres, admin_client, other_client):
    """Both offices have a file, a client, an invoice and a payment."""
    for client in (admin_client, other_client):
        case, person = file_with_client(client)
        invoice = issued_invoice(client, case["id"])
        receive(client, person["id"], amount="10.00", allocations=[{"invoice_id": invoice["id"]}])


def as_office(office):
    return SessionLocal(info={"office_id": office.id})


def test_every_table_is_protected(postgres, db_session):
    rows = db_session.execute(text(
        "SELECT c.relname, c.relrowsecurity, count(p.polname) FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public' "
        "LEFT JOIN pg_policy p ON p.polrelid = c.oid WHERE c.relkind = 'r' GROUP BY 1, 2")).all()
    found = {name: (on, policies) for name, on, policies in rows
             if name != "alembic_version" and name not in PlatformBase.metadata.tables}
    expected = {table.name: (True, 1) for table in TABLES} | {"offices": (True, 2)}  # its own, and the owner pages'
    assert found == expected, "a new table needs a policy in its migration"


def test_the_app_has_no_special_rights(postgres, db_session):
    with SessionLocal() as db:
        role = db.execute(text(
            "SELECT rolname, rolsuper, rolbypassrls, rolcreaterole FROM pg_roles WHERE rolname = current_user")).one()
        owned = db.scalar(text("SELECT count(*) FROM pg_tables WHERE tableowner = current_user"))
    assert tuple(role) == (APP_ROLE, False, False, False) and owned == 0


def test_queries_without_a_filter_see_one_office(two_offices, seed):
    with owner_engine.connect() as connection:
        both = {t.name for t in TABLES if "office_id" in t.c
                and connection.scalar(select(func.count(t.c.office_id.distinct()))) == 2}
    assert {"users", "clients", "matters", "cases", "invoices", "receipts", "audit", "payment_allocations"} <= both
    for office in (seed["office"], seed["other_office"]):
        with as_office(office) as db:
            for table in TABLES:
                owner = table.c.id if table.name == "offices" else table.c.office_id
                assert set(db.scalars(select(owner))) <= {office.id}, table.name
                if table.name in both:
                    assert db.scalar(select(func.count()).select_from(table)) > 0


def test_without_an_office_nothing_is_visible(two_offices, seed):
    with as_office(seed["office"]) as db:  # leaves its connection in the pool
        assert db.scalar(select(func.count()).select_from(Client)) == 1
    with SessionLocal() as db:
        for table in TABLES:
            assert db.scalar(select(func.count()).select_from(table)) == 0, table.name


def test_another_office_cannot_be_written(two_offices, seed):
    with as_office(seed["office"]) as db:
        changed = db.execute(update(Client).values(notes="x").where(Client.office_id == seed["other_office"].id))
        assert changed.rowcount == 0
        with pytest.raises(ProgrammingError, match="row-level security"):
            db.execute(insert(Client).values(id=uuid.uuid4(), office_id=seed["other_office"].id,
                                             type=ClientType.individual, name="x"))
        db.rollback()
        with pytest.raises(ProgrammingError, match="row-level security"):  # nor can a row be moved there
            db.execute(update(Client).values(office_id=seed["other_office"].id))


@pytest.mark.parametrize("sql", [
    "UPDATE audit SET user_id = NULL", "DELETE FROM audit", "TRUNCATE audit", "DELETE FROM clients",
    "UPDATE offices SET status = 'active'", "INSERT INTO offices (id, name) VALUES (gen_random_uuid(), 'x')",
    "ALTER TABLE clients DISABLE ROW LEVEL SECURITY", "DROP POLICY own_office ON clients",
    "ALTER TABLE audit DISABLE TRIGGER ALL", "UPDATE offices SET ends_on = NULL",
    "SELECT * FROM trial_requests", "SELECT * FROM platform_owners", "SELECT * FROM platform_log",
    "SELECT * FROM platform_office_stats()",
])
def test_rights_the_app_does_not_have(postgres, seed, sql):
    with as_office(seed["office"]) as db, pytest.raises(ProgrammingError, match="permission denied|must be owner"):
        db.execute(text(sql))


def test_email_lookup_over_all_offices(seed):
    with SessionLocal() as db:
        assert office_of_email(db, "other@example.com") == seed["other_office"].id
        assert office_of_email(db, "nobody@example.com") is None


# ----- links between offices (also on SQLite) -----

def test_every_link_checks_the_office(db_session):
    """A new table gets its second key from app/db/same_office.py; the migration has to add it too."""
    for table in TABLES:
        if owner_engine.dialect.name == "sqlite":  # its inspector does not find every key
            rows = db_session.execute(text(f"PRAGMA foreign_key_list({table.name})")).all()
            links = {}
            for number, _, _, column_name, *_ in sorted(rows):
                links.setdefault(number, []).append(rows and column_name)
            keys = {tuple(key) for key in links.values()}
        else:
            keys = {tuple(key["constrained_columns"]) for key in inspect(owner_engine).get_foreign_keys(table.name)}
        for column in table.columns:
            if any(k.column.name == "id" and "office_id" in k.column.table.c for k in column.foreign_keys):
                assert (column.name, "office_id") in keys, f"{table.name}.{column.name}"


def test_a_link_to_another_office_is_refused(admin_client, other_client, seed, db_session):
    case, _ = file_with_client(admin_client)
    stranger = create_client(other_client)
    db_session.add(MatterClient(office_id=seed["office"].id, matter_id=uuid.UUID(case["id"]),
                                client_id=uuid.UUID(stranger["id"])))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
    user = db_session.get(User, seed["admin"].id)
    user.created_by = seed["other_admin"].id
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
    assert db_session.scalar(select(func.count()).select_from(Office)) == 2
