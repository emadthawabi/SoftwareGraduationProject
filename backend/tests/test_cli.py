from sqlalchemy import func, select

from app import cli
from app.models.lists import ListItem, ListKind
from app.models.office import Office, User
from app.services.default_lists import DEFAULT_LISTS
from app.api.common import utcnow

DEFAULT_COUNT = len(DEFAULT_LISTS[ListKind.expense_category])


def categories(db, office_id):
    return db.scalar(select(func.count()).select_from(ListItem).where(
        ListItem.office_id == office_id, ListItem.kind == ListKind.expense_category,
        ListItem.deleted_at.is_(None)))


def test_create_admin_adds_default_categories(db_session, monkeypatch):
    monkeypatch.setattr(cli, "ask_password", lambda: "Correct-horse-1")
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
