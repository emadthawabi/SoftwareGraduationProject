"""The owner pages: their own login, trial requests, and the state of an office."""
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from app import cli
from app.api.common import office_today, utcnow
from app.core.config import settings
from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.lists import ListItem
from app.models.office import Office, OfficeStatus, User
from app.platform import codes
from app.platform.db import PlatformSession, platform_engine
from app.platform.models import Owner, OwnerSession, PlatformLog, TrialRequest
from tests.conftest import PASSWORD, login, new_client
from tests.test_clients import create as create_client

REQUEST = {"name": "ليلى حمدان", "office_name": "مكتب حمدان للمحاماة", "phone": "0599 123 456", "city": "نابلس",
           "email": "Layla@example.com", "team_size": "1-3"}
OFFICE = {"office_name": "مكتب حمدان للمحاماة", "admin_name": "ليلى حمدان", "admin_email": "layla@example.com",
          "temporary_password": "First-login-1", "status": "trial"}


def in_days(days):
    return (office_today() + timedelta(days=days)).isoformat()


@pytest.fixture
def clock(monkeypatch):
    """Each code works once, so the tests move the time on between logins."""
    now = SimpleNamespace(step=int(time.time()) // codes.STEP_SECONDS)
    monkeypatch.setattr(codes, "current_step", lambda: now.step)
    return now


@pytest.fixture
def owner(db_session, clock):
    row = Owner(name="المالك", email="owner@example.com", password_hash=hash_password(PASSWORD),
                code_secret=codes.new_secret(), created_at=utcnow())
    db_session.add(row)
    db_session.commit()
    return row


def owner_login(client, owner, clock, password=PASSWORD, code=None):
    clock.step += 2
    return client.post("/api/platform/login", json={
        "email": owner.email, "password": password, "code": code or codes.code_at(owner.code_secret, clock.step)})


@pytest.fixture
def owner_client(owner, clock):
    client = new_client()
    assert owner_login(client, owner, clock).status_code == 200
    return client


# ----- login -----

def test_codes_match_the_standard():
    """The numbers of RFC 6238, appendix B (the last six digits)."""
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    for seconds, code in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
        assert codes.code_at(secret, seconds // 30) == code


def test_login_needs_password_and_code(owner, clock):
    client = new_client()
    assert owner_login(client, owner, clock, password="Wrong-horse-1").status_code == 401
    assert owner_login(client, owner, clock, code="000000").status_code == 401
    assert client.get("/api/platform/offices").status_code == 401
    response = owner_login(client, owner, clock)
    assert response.status_code == 200 and response.json()["email"] == owner.email
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie and "path=/api/platform" in cookie
    assert client.get("/api/platform/me").status_code == 200


def test_a_code_works_once(owner, clock):
    code = codes.code_at(owner.code_secret, clock.step)
    body = {"email": owner.email, "password": PASSWORD, "code": code}
    assert new_client().post("/api/platform/login", json=body).status_code == 200
    assert new_client().post("/api/platform/login", json=body).status_code == 401


def test_wrong_logins_lock_the_owner(owner, clock, db_session):
    for _ in range(settings.lockout_attempts):
        assert owner_login(new_client(), owner, clock, code="000000").status_code == 401
    assert owner_login(new_client(), owner, clock).status_code == 401
    assert len(db_session.scalars(select(PlatformLog).where(PlatformLog.action == "login_failure")).all()) == 6


def test_unknown_owner_gets_the_same_answer(owner, clock):
    wrong = owner_login(new_client(), owner, clock, code="000000")
    unknown = new_client().post("/api/platform/login", json={"email": "x@example.com", "password": "x", "code": "123456"})
    assert (unknown.status_code, unknown.json()) == (wrong.status_code, wrong.json())


def test_logout_and_expiry_end_the_session(owner_client, owner, clock, db_session):
    token = owner_client.cookies.get("owner_session")
    assert owner_client.post("/api/platform/logout").status_code == 204
    old = new_client()
    assert old.get("/api/platform/me", headers={"Cookie": f"owner_session={token}"}).status_code == 401
    assert owner_login(owner_client, owner, clock).status_code == 200
    for row in db_session.scalars(select(OwnerSession)):
        row.expires_at = utcnow()
    db_session.commit()
    assert owner_client.get("/api/platform/me").status_code == 401


def test_office_users_and_owners_are_strangers(admin_client, owner_client):
    from app.main import app

    routes = [(method, path) for path, methods in app.openapi()["paths"].items() for method in methods
              if path.startswith("/api/platform") and path not in ("/api/platform/login", "/api/platform/logout")]
    assert len(routes) >= 9
    some_id = "11111111-1111-1111-1111-111111111111"
    for method, path in routes:
        url = path.replace("{office_id}", some_id).replace("{request_id}", some_id)
        assert admin_client.request(method, url, json={}).status_code == 401, path
    assert owner_client.get("/api/clients").status_code == 401


# ----- trial requests -----

def test_a_visitor_asks_and_the_owner_accepts(owner_client, db_session, seed):
    response = new_client().post("/api/trial-requests", json=REQUEST)
    assert response.status_code == 201 and response.json() == {"status": "received"}
    [item] = owner_client.get("/api/platform/requests").json()
    assert (item["office_name"], item["email"], item["status"]) == (REQUEST["office_name"], "layla@example.com", "new")

    url = f"/api/platform/requests/{item['id']}/accept"
    assert owner_client.post(url, json=OFFICE).status_code == 422  # a trial needs its last day
    office = owner_client.post(url, json={**OFFICE, "ends_on": in_days(14)})
    assert office.status_code == 201, office.text
    assert (office.json()["status"], office.json()["users"], office.json()["read_only"]) == ("trial", 1, False)
    assert owner_client.post(url, json={**OFFICE, "ends_on": in_days(14)}).status_code == 409
    assert owner_client.get("/api/platform/requests").json() == []
    assert len(owner_client.get("/api/platform/requests?status=accepted").json()) == 1

    admin = new_client()
    assert login(admin, "layla@example.com", OFFICE["temporary_password"]).json()["must_change_password"] is True
    me = admin.post("/api/auth/change-password", json={
        "current_password": OFFICE["temporary_password"], "new_password": "My-own-pass-1"}).json()
    assert (me["office_status"], me["office_ends_on"], me["read_only"]) == ("trial", in_days(14), False)
    assert len(admin.get("/api/lists").json()) > 10 and admin.get("/api/clients").json() == []
    create_client(admin)

    detail = owner_client.get(f"/api/platform/offices/{office.json()['id']}").json()
    assert detail["request"]["phone"] == REQUEST["phone"] and detail["last_login_at"]
    assert [row["action"] for row in detail["log"]] == ["office_created"]
    assert "First-login" not in str(detail)
    new_id = db_session.scalar(select(Office.id).where(Office.name == OFFICE["office_name"]))
    assert db_session.scalars(select(AuditLog.id).where(AuditLog.office_id == new_id)).first() is not None


def test_reject_with_a_note(owner_client):
    new_client().post("/api/trial-requests", json=REQUEST)
    [item] = owner_client.get("/api/platform/requests").json()
    url = f"/api/platform/requests/{item['id']}/reject"
    assert owner_client.post(url, json={"note": "ليس مكتب محاماة"}).json()["status"] == "rejected"
    assert owner_client.post(url, json={}).status_code == 409


@pytest.mark.parametrize("change", [
    {"name": " "}, {"phone": "abc"}, {"phone": "12"}, {"email": "x"}, {"team_size": "7"}, {"city": ""}, {"office_name": "x" * 201}])
def test_request_validation(anon, change):
    assert anon.post("/api/trial-requests", json={**REQUEST, **change}).status_code == 422


def test_programs_and_floods_are_stopped(anon, db_session):
    assert anon.post("/api/trial-requests", json={**REQUEST, "website": "http://spam"}).status_code == 201
    assert db_session.scalar(select(TrialRequest.id)) is None
    answers = [anon.post("/api/trial-requests", json=REQUEST).status_code for _ in range(settings.trial_requests_per_ip)]
    assert answers == [201] * (settings.trial_requests_per_ip - 1) + [429]


def test_new_office_with_a_used_email_leaves_nothing(owner_client, seed, db_session):
    body = {**OFFICE, "admin_email": "other@example.com", "ends_on": in_days(14)}
    assert owner_client.post("/api/platform/offices", json=body).status_code == 409
    assert owner_client.post("/api/platform/offices", json={**OFFICE, "temporary_password": "1234567890",
                                                            "ends_on": in_days(14)}).status_code == 422
    assert len(db_session.scalars(select(Office)).all()) == 2


# ----- the state of an office -----

def set_state(owner_client, seed, status, ends_on=None):
    response = owner_client.patch(f"/api/platform/offices/{seed['office'].id}", json={"status": status, "ends_on": ends_on})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("status,ends_on", [("read_only", None), ("trial", -1), ("active", -1)])
def test_a_read_only_office_can_look_but_not_change(owner_client, admin_client, other_client, seed, status, ends_on):
    person = create_client(admin_client)
    state = set_state(owner_client, seed, status, None if ends_on is None else in_days(ends_on))
    assert state["read_only"] is True
    assert admin_client.get(f"/api/clients/{person['id']}").status_code == 200
    for method, url in (("post", "/api/clients"), ("patch", f"/api/clients/{person['id']}"),
                        ("delete", f"/api/clients/{person['id']}")):
        response = admin_client.request(method, url, json={"name": "x", "type": "individual"})
        assert (response.status_code, response.json()) == (403, {"detail": "The office is read-only"}), method
    fresh = new_client()
    assert login(fresh, "admin@example.com").json()["read_only"] is True
    assert fresh.post("/api/auth/refresh").status_code == 200
    assert fresh.post("/api/auth/change-password", json={
        "current_password": PASSWORD, "new_password": "My-own-pass-1"}).status_code == 200
    assert fresh.post("/api/auth/logout").status_code == 204
    create_client(other_client)  # the other office is not touched
    assert set_state(owner_client, seed, "active", in_days(0))["read_only"] is False  # the last day still counts


def test_suspend_and_bring_back(owner_client, admin_client, seed):
    set_state(owner_client, seed, "suspended")
    assert admin_client.get("/api/clients").status_code == 401
    assert login(new_client(), "admin@example.com").status_code == 401
    set_state(owner_client, seed, "active")
    assert login(new_client(), "admin@example.com").status_code == 200
    changes = [row for row in owner_client.get("/api/platform/log").json() if row["action"] == "office_changed"]
    assert [row["details"]["after"]["status"] for row in changes] == ["active", "suspended"]


def test_the_owner_sees_totals_but_no_office_data(owner_client, admin_client, seed):
    create_client(admin_client, name="اسم سري")
    answer = owner_client.get("/api/platform/offices")
    row = next(o for o in answer.json() if o["id"] == str(seed["office"].id))
    assert row["users"] == 2 and row["last_login_at"]
    assert set(row) == {"id", "name", "phone", "status", "ends_on", "read_only", "created_at", "users",
                        "storage_bytes", "last_login_at"}
    detail = owner_client.get(f"/api/platform/offices/{seed['office'].id}")
    assert "اسم سري" not in answer.text + detail.text and "admin@example.com" not in detail.text


@pytest.mark.parametrize("sql", [
    "SELECT name FROM clients", "SELECT * FROM matters", "SELECT * FROM invoices", "SELECT * FROM s_attach",
    "SELECT email FROM users", "SELECT * FROM audit", "UPDATE users SET password_hash = 'x'",
    "UPDATE offices SET name = 'x'", "DELETE FROM offices", "DELETE FROM platform_log", "UPDATE platform_log SET action = 'x'",
    "INSERT INTO platform_owners (id) VALUES (gen_random_uuid())",
])
def test_the_database_refuses_the_owner_pages_everything_else(seed, sql):
    if platform_engine.dialect.name != "postgresql":
        pytest.skip("database roles exist on PostgreSQL only")
    with PlatformSession(info={"office_id": seed["office"].id}) as db, pytest.raises(ProgrammingError, match="permission denied"):
        db.execute(text(sql))


# ----- command line -----

def test_create_owner(db_session, clock, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ask_password", lambda *_: PASSWORD)
    monkeypatch.setattr(codes, "new_secret", lambda: "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
    monkeypatch.setattr(cli, "new_secret", codes.new_secret)
    monkeypatch.setattr("builtins.input", lambda _: "000000")
    assert cli.create_owner("المالك", "me@example.com") == 1
    assert db_session.scalar(select(Owner.id)) is None
    monkeypatch.setattr("builtins.input", lambda _: codes.code_at(codes.new_secret(), clock.step))
    assert cli.create_owner("المالك", "Me@example.com") == 0
    assert "GEZD GNBV" in capsys.readouterr().out
    owner = db_session.scalar(select(Owner))
    assert owner.email == "me@example.com" and owner.password_hash != PASSWORD
    assert cli.create_owner("المالك", "me@example.com") == 1
    assert owner_login(new_client(), owner, clock).status_code == 200


def test_offices_made_before_have_no_end(db_session, seed):
    assert db_session.scalar(select(Office.ends_on).where(Office.id == seed["office"].id)) is None
    assert db_session.scalar(select(User.id)) and seed["office"].status == OfficeStatus.active
