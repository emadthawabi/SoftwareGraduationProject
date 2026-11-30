from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import settings
from app.db.base import Base
import app.models  # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]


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
    assert table_names() == set(Base.metadata.tables)
    assert len(table_names()) == 32

    command.downgrade(cfg, "base")
    assert table_names() == set()

    command.upgrade(cfg, "head")
    assert len(table_names()) == 32


def test_models_and_migrations_match():
    cfg = alembic_config()
    command.upgrade(cfg, "head")
    command.check(cfg)
