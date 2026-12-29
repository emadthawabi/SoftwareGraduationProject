import uuid

import pytest
from sqlalchemy import func, select

from app import cli
from app.models.lists import ListItem, ListKind
from app.models.office import Office, User
from app.services.default_lists import DEFAULT_LISTS
from app.api.common import utcnow
from tests.conftest import login, new_client

DEFAULT_COUNT = len(DEFAULT_LISTS[ListKind.expense_category])


def categories(db, office_id):
    return db.scalar(select(func.count()).select_from(ListItem).where(
        ListItem.office_id == office_id, ListItem.kind == ListKind.expense_category,
        ListItem.deleted_at.is_(None)))


def test_create_admin_adds_default_categories(db_session, monkeypatch):
    monkeypatch.setattr(cli, "ask_password", lambda *_: "Correct-horse-1")
    assert cli.create_admin("مكتب جديد", "المدير", " New@Example.com ") == 0
    user = db_session.scalar(select(User).where(User.email == "new@example.com"))
    assert user is not None and categories(db_session, user.office_id) == DEFAULT_COUNT
    names = set(db_session.scalars(select(ListItem.name).where(ListItem.office_id == user.office_id)))
    assert "إيجار" in names and "أخرى" in names
    assert cli.create_admin("مكتب آخر", "x", "new@example.com") == 1


def test_seed_lists_fills_existing_offices_once(seed, db_session):
    assert cli.seed_lists() == 0
    for office in (seed["office"], seed["other_office"]):
        assert categories(db_session, office.id) == DEFAULT_COUNT
    rent = db_session.scalar(select(ListItem).where(
        ListItem.office_id == seed["office"].id, ListItem.name == "إيجار"))
    rent.deleted_at = utcnow()
    db_session.commit()
    assert cli.seed_lists() == 0
    assert categories(db_session, seed["office"].id) == DEFAULT_COUNT - 1
    assert db_session.scalar(select(func.count()).select_from(Office)) == 2


def offices(db):
    return db.scalar(select(func.count()).select_from(Office))


def test_create_admin_refuses_an_existing_office_name(seed, db_session, monkeypatch):
    monkeypatch.setattr(cli, "ask_password", lambda *_: "Correct-horse-1")
    name = seed["office"].name
    assert cli.create_admin(f" {name} ", "x", "second@example.com") == 1
    assert offices(db_session) == 2
    assert cli.create_admin(name, "x", "second@example.com", new_office=True) == 0
    assert offices(db_session) == 3


def test_add_admin_repairs_an_office(seed, db_session, monkeypatch):
    monkeypatch.setattr(cli, "ask_password", lambda *_: "Correct-horse-1")
    seed["admin"].is_active = False
    db_session.commit()
    assert cli.add_admin(uuid.uuid4(), "مدير", "repair@example.com") == 1
    assert cli.add_admin(seed["office"].id, "مدير", "admin@example.com") == 1
    assert cli.add_admin(seed["office"].id, "مدير", " Repair@Example.com ") == 0
    assert offices(db_session) == 2
    client = new_client()
    assert login(client, "repair@example.com").json()["role"] == "admin"


@pytest.mark.parametrize("name,email", [(" ", "a@example.com"), ("x", "not-an-email"),
                                        ("x", "a" * 250 + "@example.com")])
def test_cli_checks_name_and_email(db_session, monkeypatch, name, email):
    monkeypatch.setattr(cli, "ask_password", lambda *_: pytest.fail("asked for a password"))
    assert cli.create_admin("مكتب", name, email) == 1
    assert offices(db_session) == 0


def test_cli_password_rules(monkeypatch, capsys):
    good = "Correct-horse-1"
    typed = iter(["short", "x1" * 65, "1234567890", "someone@example.com", good, good])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(typed))
    assert cli.ask_password("someone@example.com", "x") == good
    out = capsys.readouterr().out
    for text in ("at least 10", "at most 128", "too common", "your email or name"):
        assert text in out


def test_setup_app_user(db_session, tmp_path, capsys, monkeypatch):
    """The app can work with only the limited login; the password is written to .env, never shown."""
    from sqlalchemy import create_engine
    from sqlalchemy.exc import ProgrammingError

    from app.db.session import APP_ROLE, owner_engine

    env = tmp_path / ".env"
    env.write_text("JWT_SECRET=x\nAPP_DATABASE_URL=old\n", encoding="utf-8")
    if owner_engine.dialect.name != "postgresql":
        assert cli.setup_app_user(env) == 1
        return
    assert cli.setup_app_user(env) == 0
    first, second, third = env.read_text(encoding="utf-8").splitlines()
    assert first == "JWT_SECRET=x" and second.startswith("APP_DATABASE_URL=postgresql")
    assert third.startswith("PLATFORM_DATABASE_URL=postgresql")
    url = second.split("=", 1)[1]
    assert url not in capsys.readouterr().out
    limited = create_engine(url)
    try:
        with limited.connect() as connection:
            assert connection.exec_driver_sql("SELECT current_user").scalar() == APP_ROLE
            assert connection.exec_driver_sql("SELECT count(*) FROM users").scalar() == 0
            with pytest.raises(ProgrammingError):
                connection.exec_driver_sql("CREATE TABLE x (id int)")
    finally:
        limited.dispose()
