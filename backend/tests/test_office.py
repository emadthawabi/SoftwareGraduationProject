from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from tests.conftest import login, new_client


def test_office_needs_login(anon):
    assert anon.get("/api/office").status_code == 401
    assert anon.patch("/api/office", json={"name": "x"}).status_code == 401


def test_every_user_reads_their_own_office(lawyer_client, other_client, seed):
    mine = lawyer_client.get("/api/office").json()
    assert mine["id"] == str(seed["office"].id) and mine["name"] == "مكتب الاختبار"
    assert mine["status"] == "active" and mine["phone"] is None
    assert other_client.get("/api/office").json()["id"] == str(seed["other_office"].id)


def test_only_admins_edit(lawyer_client, admin_client, db_session, seed):
    assert lawyer_client.patch("/api/office", json={"name": "مكتب آخر"}).status_code == 403
    changed = admin_client.patch("/api/office", json={"name": "  مكتب العدالة  ", "phone": "092345678",
                                                      "address": "نابلس - شارع رفيديا", "status": "suspended"})
    assert changed.status_code == 200
    body = changed.json()
    assert body["name"] == "مكتب العدالة" and body["phone"] == "092345678"
    assert body["address"] == "نابلس - شارع رفيديا" and body["status"] == "active"
    row = db_session.scalar(select(AuditLog).where(AuditLog.table_name == "offices",
                                                   AuditLog.action == AuditAction.update))
    assert row.user_id == seed["admin"].id and row.record_id == seed["office"].id
    assert row.before == {"name": "مكتب الاختبار", "phone": None, "address": None}
    assert row.after == {"name": "مكتب العدالة", "phone": "092345678", "address": "نابلس - شارع رفيديا"}
    assert admin_client.patch("/api/office", json={"phone": None}).json()["phone"] is None


def test_validation(admin_client):
    for bad in ({"name": None}, {"name": ""}, {"phone": "1" * 51}, {"address": "x" * 301}):
        assert admin_client.patch("/api/office", json=bad).status_code == 422, bad


def test_other_office_is_untouched(admin_client, other_client):
    other_client.patch("/api/office", json={"name": "مكتبهم"})
    assert admin_client.get("/api/office").json()["name"] == "مكتب الاختبار"


def test_office_name_in_login_and_me(seed, admin_client):
    client = new_client()
    assert login(client, "lawyer@example.com").json()["office_name"] == "مكتب الاختبار"
    admin_client.patch("/api/office", json={"name": "مكتب العدالة"})
    assert client.get("/api/auth/me").json()["office_name"] == "مكتب العدالة"
