import atexit
import os
import shutil
import tempfile
from pathlib import Path

TEST_DB = Path(tempfile.gettempdir()) / "legal_office_test.db"
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def choose_database_url() -> str:
    if os.environ.get("PG_TESTS") != "1":
        return f"sqlite:///{TEST_DB}"
    from dotenv import dotenv_values
    from sqlalchemy.engine import make_url

    real = make_url(dotenv_values(ENV_FILE)["DATABASE_URL"])
    url = real.set(database=f"{real.database}_test")
    if not url.database.endswith("_test"):
        raise RuntimeError("Refusing to run tests on a database whose name does not end in _test")
    return url.render_as_string(hide_password=False)


os.environ["DATABASE_URL"] = choose_database_url()
os.environ["PGOPTIONS"] = "-c lock_timeout=15s"  # PostgreSQL: a test that waits for its own lock fails instead of hanging
os.environ["JWT_SECRET"] = "test-secret-not-used-in-production-000000"
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="legal_office_storage_")
atexit.register(shutil.rmtree, os.environ["STORAGE_DIR"], ignore_errors=True)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

PASSWORD = "Correct-horse-1"
BASE_URL = "https://testserver"


# Functions created by migrations 0002, 0004 and 0005 (PostgreSQL only).
DATABASE_FUNCTIONS = (
    "audit_append_only", "rule_receipt_allocations", "rule_allocation_target", "rule_paid_target",
    "rule_exec_handover", "rule_matter_detail", "rule_office_file_detail",
    "rule_removed_invoice", "rule_removed_line", "rule_removed_installment", "rule_payment_on_removed",
)


def reset_tables():
    from app.db.base import Base
    from app.db.session import engine
    import app.models  # noqa: F401

    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
        if engine.dialect.name == "postgresql":
            for function in DATABASE_FUNCTIONS:
                connection.exec_driver_sql(f"DROP FUNCTION IF EXISTS {function}() CASCADE")


@pytest.fixture(autouse=True)
def fresh_rate_limit():
    from app.core import rate_limit

    rate_limit.reset()


@pytest.fixture
def db_session():
    from app.db.base import Base
    from app.db.session import SessionLocal, engine

    reset_tables()
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        yield session
    reset_tables()


def make_office(db, name="مكتب الاختبار"):
    from app.models.office import Office

    office = Office(name=name)
    db.add(office)
    db.flush()
    return office


def make_user(db, office, email, role="admin", must_change_password=False, password=PASSWORD):
    from app.core.security import hash_password
    from app.models.office import User, UserRole

    user = User(office_id=office.id, name=email.split("@")[0], email=email,
                password_hash=hash_password(password), role=UserRole(role),
                must_change_password=must_change_password)
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def seed(db_session):
    office = make_office(db_session)
    admin = make_user(db_session, office, "admin@example.com", "admin")
    lawyer = make_user(db_session, office, "lawyer@example.com", "lawyer")
    other_office = make_office(db_session, "مكتب آخر")
    other_admin = make_user(db_session, other_office, "other@example.com", "admin")
    db_session.commit()
    return {"office": office, "admin": admin, "lawyer": lawyer,
            "other_office": other_office, "other_admin": other_admin}


def new_client():
    from app.main import app

    return TestClient(app, base_url=BASE_URL)


def login(client, email, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


@pytest.fixture
def anon(seed):
    return new_client()


@pytest.fixture
def admin_client(seed):
    client = new_client()
    assert login(client, "admin@example.com").status_code == 200
    return client


@pytest.fixture
def lawyer_client(seed):
    client = new_client()
    assert login(client, "lawyer@example.com").status_code == 200
    return client


@pytest.fixture
def other_client(seed):
    client = new_client()
    assert login(client, "other@example.com").status_code == 200
    return client
