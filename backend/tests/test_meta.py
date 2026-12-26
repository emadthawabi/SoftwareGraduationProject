import enum
import importlib
import pkgutil
import re

import app.models
from app.schemas.audit import TABLE_LABELS
from app.schemas.dashboard import AttentionKind
from app.schemas.finance import PaymentStatus
from app.schemas.search import SearchType
from tests.conftest import login, make_user, new_client

ARABIC = re.compile("[\u0621-\u064A]")


def all_enums():
    """Every text enum of the models, plus the three that only exist in schemas."""
    found = {PaymentStatus, AttentionKind, SearchType}
    for module_info in pkgutil.iter_modules(app.models.__path__):
        module = importlib.import_module(f"app.models.{module_info.name}")
        for value in vars(module).values():
            if isinstance(value, type) and issubclass(value, enum.Enum) and issubclass(value, str):
                found.add(value)
    return found


def test_meta_needs_login(anon):
    assert anon.get("/api/meta").status_code == 401


def test_meta_needs_changed_password(db_session, seed):
    make_user(db_session, seed["office"], "new@example.com", "lawyer", must_change_password=True)
    db_session.commit()
    client = new_client()
    assert login(client, "new@example.com").status_code == 200
    assert client.get("/api/meta").status_code == 403


def test_every_enum_member_has_an_arabic_label_in_order(lawyer_client):
    enums = lawyer_client.get("/api/meta").json()["enums"]
    assert set(enums) == {cls.__name__ for cls in all_enums()}
    for cls in all_enums():
        options = enums[cls.__name__]
        assert [option["value"] for option in options] == [member.value for member in cls], cls.__name__
        for option in options:
            assert ARABIC.search(option["label"]), (cls.__name__, option)


def test_matter_status_labels(lawyer_client):
    options = lawyer_client.get("/api/meta").json()["enums"]["MatterStatus"]
    assert [option["label"] for option in options] == ["جارية", "معلقة", "مغلقة"]


def test_audit_tables_are_the_tables_the_audit_log_accepts(lawyer_client, admin_client):
    tables = lawyer_client.get("/api/meta").json()["audit_tables"]
    assert [t["value"] for t in tables] == list(TABLE_LABELS)
    for table in tables:
        assert ARABIC.search(table["label"]), table
        assert admin_client.get("/api/audit", params={"table": table["value"]}).status_code == 200
