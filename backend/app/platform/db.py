"""The owner pages use their own limited PostgreSQL role (migration 0009).

It can add an office with its first admin and change an office's state. It has no rights at all on
clients, files, invoices or any other table of an office, so the owner pages cannot show them.
"""
from collections.abc import Iterator

from psycopg import sql
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.session import OPTIONS, SET_OFFICE, engine as app_engine

PLATFORM_ROLE = f"{make_url(settings.database_url).database}_platform"

if app_engine.dialect.name == "sqlite":  # no roles: the tests' one database
    platform_engine = app_engine
else:
    # Few people use these pages: a small pool is enough.
    platform_engine = create_engine(settings.platform_database_url or settings.database_url, pool_size=2, **OPTIONS)

    @event.listens_for(platform_engine, "connect")
    def _use_role(dbapi_connection, _):
        if settings.platform_database_url is None:
            dbapi_connection.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(PLATFORM_ROLE)))
            dbapi_connection.commit()

PlatformSession = sessionmaker(bind=platform_engine, expire_on_commit=False)


@event.listens_for(PlatformSession, "after_begin")
def _set_office(session, _transaction, connection):
    office_id = session.info.get("office_id")  # only while a new office is being made
    if office_id and connection.dialect.name == "postgresql":
        connection.execute(SET_OFFICE, {"v": str(office_id)})


def get_platform_db() -> Iterator[Session]:
    with PlatformSession() as session:
        yield session
