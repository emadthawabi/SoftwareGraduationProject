from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import settings
from app.db.base import Base
from app.platform.models import PlatformBase
import app.models  # noqa: F401
from tests.conftest import reset_tables

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def empty_database():
    """The migrations start from nothing; other tests leave the tables of the models behind."""
    reset_tables()
    yield
    reset_tables()


def alembic_config() -> Config:
    return Config(str(BACKEND / "alembic.ini"))


def table_names() -> set[str]:
    engine = create_engine(settings.database_url)
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def test_upgrade_downgrade_upgrade():
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    assert table_names() == set(Base.metadata.tables) | set(PlatformBase.metadata.tables)
    assert len(table_names()) == 36

    command.downgrade(cfg, "base")
    assert table_names() == set()

    command.upgrade(cfg, "head")
    assert len(table_names()) == 36


def test_models_and_migrations_match():
    cfg = alembic_config()
    command.upgrade(cfg, "head")
    command.check(cfg)


def test_old_sessions_get_a_start_date():
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "0005")
    engine = create_engine(settings.database_url)
    try:
        office, user, session, when = "1" * 32, "2" * 32, "3" * 32, "2026-01-02 03:04:05"
        with engine.begin() as connection:  # dates given: 0001's now() defaults do not exist on SQLite
            connection.exec_driver_sql(
                "INSERT INTO offices (id, name, created_at, updated_at) "
                f"VALUES ('{office}', 'x', '{when}', '{when}')")
            connection.exec_driver_sql(
                "INSERT INTO users (id, office_id, name, email, password_hash, role, created_at, updated_at) "
                f"VALUES ('{user}', '{office}', 'x', 'x@example.com', 'x', 'admin', '{when}', '{when}')")
            connection.exec_driver_sql(
                "INSERT INTO auth_sessions (id, office_id, user_id, refresh_token_hash, created_at, expires_at) "
                f"VALUES ('{session}', '{office}', '{user}', 'h', '{when}', '{when}')")
        command.upgrade(cfg, "head")
        with engine.connect() as connection:
            started, reason = connection.exec_driver_sql(
                "SELECT started_at, revoked_reason FROM auth_sessions").one()
        assert str(started).startswith("2026-01-02 03:04:05") and reason is None
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")
