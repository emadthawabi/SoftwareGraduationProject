"""Database connections.

The web app works as the limited PostgreSQL role APP_ROLE, which sees only the rows of the
office in the setting app.office_id (migration 0008). The command line works on several offices, so
it uses OwnerSession, which is not limited. Never use OwnerSession in app/api.
"""
import uuid
from collections.abc import Iterator

from fastapi import Depends
from psycopg import sql
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.security import AuthContext, get_auth, request_session
from app.models.office import AuthSession, User

APP_ROLE = f"{make_url(settings.database_url).database}_app"  # the name migration 0008 gives it

# hide_parameters: error logs must not hold client data or password hashes
OPTIONS = {"pool_pre_ping": True, "hide_parameters": True}
engine = create_engine(settings.app_database_url or settings.database_url, **OPTIONS)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@event.listens_for(engine, "connect")
def _prepare_connection(dbapi_connection, _):
    if engine.dialect.name == "sqlite":
        dbapi_connection.execute("PRAGMA foreign_keys=ON")
    elif settings.app_database_url is None:
        # Connected as the owner: give up its rights. APP_DATABASE_URL logs in as the role itself.
        dbapi_connection.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(APP_ROLE)))
        dbapi_connection.commit()  # else the pool's rollback would undo it


# SQLite has no roles: there both are the same.
owner_engine = engine if engine.dialect.name == "sqlite" else create_engine(settings.database_url, **OPTIONS)
OwnerSession = sessionmaker(bind=owner_engine, expire_on_commit=False)

SET_OFFICE = text("SELECT set_config('app.office_id', :v, true)")  # true: only for this transaction


@event.listens_for(SessionLocal, "after_begin")
def _set_office(session, _transaction, connection):
    office_id = session.info.get("office_id")
    if office_id and connection.dialect.name == "postgresql":
        connection.execute(SET_OFFICE, {"v": str(office_id)})


def use_office(db: Session, office_id: uuid.UUID) -> None:
    """From now on this session works for this office."""
    db.info["office_id"] = office_id
    if db.in_transaction() and db.get_bind().dialect.name == "postgresql":
        db.execute(SET_OFFICE, {"v": str(office_id)})


def _lookup(db: Session, function: str, column, value: str) -> uuid.UUID | None:
    if db.get_bind().dialect.name == "postgresql":
        return db.scalar(select(getattr(func, function)(value)))
    return db.scalar(select(column.class_.office_id).where(column == value))


def office_of_email(db: Session, email: str) -> uuid.UUID | None:
    """The office of the user with this email, in all offices: an email can be used only once."""
    return _lookup(db, "office_of_email", User.email, email)


def office_of_token(db: Session, token_hash: str) -> uuid.UUID | None:
    return _lookup(db, "office_of_token", AuthSession.refresh_token_hash, token_hash)


def get_db(auth: AuthContext = Depends(get_auth), session: Session = Depends(request_session)) -> Session:
    session.info["office_id"] = auth.office_id
    return session


def get_public_db() -> Iterator[Session]:
    """Login, refresh and logout: no office yet. Find it with office_of_...(), then use_office()."""
    with SessionLocal() as session:
        yield session
