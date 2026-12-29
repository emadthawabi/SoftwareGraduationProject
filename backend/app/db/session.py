from collections.abc import Iterator

from fastapi import Depends
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.security import AuthContext, get_auth, request_session

# hide_parameters: error logs must not hold client data or password hashes
engine = create_engine(settings.database_url, pool_pre_ping=True, hide_parameters=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@event.listens_for(engine, "connect")
def _sqlite_foreign_keys(dbapi_connection, _):
    if engine.dialect.name == "sqlite":
        dbapi_connection.execute("PRAGMA foreign_keys=ON")


@event.listens_for(SessionLocal, "after_begin")
def _set_office(session, _transaction, connection):
    office_id = session.info.get("office_id")
    if office_id and connection.dialect.name == "postgresql":
        connection.execute(text("SELECT set_config('app.office_id', :v, true)"), {"v": str(office_id)})


def get_db(auth: AuthContext = Depends(get_auth), session: Session = Depends(request_session)) -> Session:
    session.info["office_id"] = auth.office_id
    return session


def get_public_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session