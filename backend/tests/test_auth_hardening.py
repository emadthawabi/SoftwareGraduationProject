"""Sessions, admins and password guessing: the findings of the security audit (A-01 ... A-22)."""
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.api import auth as auth_api
from app.core import rate_limit
from app.core.config import settings
from app.db.session import owner_engine as engine
from app.models.audit import AuditAction, AuditLog
from app.models.office import AuthSession, Office, OfficeStatus, User, UserRole
from tests.conftest import PASSWORD, login, make_user, new_client

NEW_ADMIN = {"name": "ثان", "email": "second@example.com", "role": "admin", "temporary_password": "Temporary-123"}


def cookie(client, name="refresh_token"):
    return next(c.value for c in client.cookies.jar if c.name == name)


def replay(refresh_token):
    return new_client().post("/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh_token}"})


def audit_count(db, action):
    return db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == action))


def second_admin(db, seed, email="second@example.com"):
    user = make_user(db, seed["office"], email, "admin")
    db.commit()
    client = new_client()
    assert login(client, email).status_code == 200
    return user, client


def change(client, current=PASSWORD, new="Brand-new-456"):
    return client.post("/api/auth/change-password", json={"current_password": current, "new_password": new})


# ----- every request is checked against the database (A-01, A-03) -----

def test_deactivated_admin_cannot_come_back(admin_client, db_session, seed):
    user, client = second_admin(db_session, seed)
    assert admin_client.post(f"/api/users/{user.id}/deactivate").status_code == 200
    assert client.post(f"/api/users/{user.id}/activate").status_code == 401
    assert client.get("/api/meta").status_code == 401


def test_demotion_ends_the_sessions(admin_client, db_session, seed):
    user, client = second_admin(db_session, seed)
    refresh = cookie(client)
    assert admin_client.patch(f"/api/users/{user.id}", json={"role": "lawyer"}).status_code == 200
    assert client.post("/api/users", json={**NEW_ADMIN, "email": "third@example.com"}).status_code == 401
    assert replay(refresh).status_code == 401
    assert admin_client.get("/api/users").status_code == 200  # nobody else is logged out


def test_role_and_password_flag_come_from_the_database(admin_client, db_session, seed):
    user = db_session.get(User, seed["admin"].id)
    user.role = UserRole.lawyer
    db_session.commit()
    assert admin_client.get("/api/users").status_code == 403
    user.must_change_password = True
    db_session.commit()
    assert admin_client.get("/api/meta").status_code == 403


def test_logout_ends_the_access_token_at_once(lawyer_client, db_session):
    access = cookie(lawyer_client, "access_token")
    assert lawyer_client.post("/api/auth/logout").status_code == 204
    client = new_client()
    client.cookies.set("access_token", access)
    assert client.get("/api/auth/me").status_code == 401
    assert audit_count(db_session, AuditAction.logout) == 1


def test_logout_ends_the_session_a_refresh_just_made(lawyer_client):
    old = cookie(lawyer_client, "refresh_token")
    assert lawyer_client.post("/api/auth/refresh").status_code == 200
    late = new_client()  # the logout was sent with the token the refresh replaced
    assert late.post("/api/auth/logout", headers={"Cookie": f"refresh_token={old}"}).status_code == 204
    assert lawyer_client.get("/api/auth/me").status_code == 401


def test_suspended_office_is_shut_out(lawyer_client, db_session, seed):
    db_session.get(Office, seed["office"].id).status = OfficeStatus.suspended
    db_session.commit()
    assert change(lawyer_client).status_code == 401
    for url in ("/api/clients", "/api/auth/me", "/api/meta"):
        assert lawyer_client.get(url).status_code == 401


# ----- admins (A-02, A-04) -----

def test_admin_cannot_activate_or_reset_himself(admin_client, seed):
    me = seed["admin"].id
    assert admin_client.post(f"/api/users/{me}/activate").status_code == 400
    response = admin_client.post(f"/api/users/{me}/reset-password", json={"temporary_password": "Temporary-123"})
    assert response.status_code == 400
    assert response.json()["detail"] == "Use change password for your own account"
    assert login(new_client(), "admin@example.com").status_code == 200


@pytest.mark.parametrize("method,path,body", [("post", "deactivate", None), ("patch", "", {"role": "lawyer"})])
def test_the_last_admin_stays(admin_client, db_session, seed, monkeypatch, method, path, body):
    """The other request won: the acting admin is no longer one by the time the office is locked."""
    other, _ = second_admin(db_session, seed)
    from app.api import users as users_api
    original = users_api.lock_office

    def other_request_first(db, auth):
        db.get(User, auth.user_id).role = UserRole.lawyer
        db.flush()
        original(db, auth)

    monkeypatch.setattr(users_api, "lock_office", other_request_first)
    url = f"/api/users/{other.id}" + (f"/{path}" if path else "")
    response = getattr(admin_client, method)(url, **({"json": body} if body else {}))
    assert response.status_code == 409
    assert response.json()["detail"] == "The office needs at least one active admin"
    db_session.refresh(other)
    assert other.is_active and other.role == UserRole.admin


def test_one_of_two_admins_can_be_removed(admin_client, db_session, seed):
    other, _ = second_admin(db_session, seed)
    assert admin_client.post(f"/api/users/{other.id}/deactivate").status_code == 200
    # An admin who is already inactive can be demoted: the office keeps the one it has.
    assert admin_client.patch(f"/api/users/{other.id}", json={"role": "lawyer"}).status_code == 200


# ----- refresh (A-05, A-08, A-17) -----

def test_two_tabs_refreshing_keep_the_session(lawyer_client, db_session):
    old = cookie(lawyer_client)
    assert lawyer_client.post("/api/auth/refresh").status_code == 200
    second = replay(old)
    assert second.status_code == 409
    assert second.json()["detail"] == "Refresh already done"
    assert not second.headers.get_list("set-cookie")
    assert lawyer_client.get("/api/auth/me").status_code == 200
    assert lawyer_client.post("/api/auth/refresh").status_code == 200
    assert audit_count(db_session, AuditAction.token_reuse) == 0


def test_late_reuse_ends_everything_and_is_audited(lawyer_client, db_session, monkeypatch):
    old = cookie(lawyer_client)
    assert lawyer_client.post("/api/auth/refresh").status_code == 200
    monkeypatch.setattr(settings, "refresh_grace_seconds", 0)
    assert replay(old).status_code == 401
    assert lawyer_client.get("/api/auth/me").status_code == 401
    assert audit_count(db_session, AuditAction.token_reuse) == 1


@pytest.mark.parametrize("end", ["logout", "password"])
def test_old_revoked_token_logs_nobody_else_out(lawyer_client, db_session, end):
    other_device = new_client()
    assert login(other_device, "lawyer@example.com").status_code == 200
    old = cookie(lawyer_client)
    if end == "logout":
        assert lawyer_client.post("/api/auth/logout").status_code == 204
    else:
        assert change(lawyer_client).status_code == 200
        assert login(other_device, "lawyer@example.com", "Brand-new-456").status_code == 200
    assert replay(old).status_code == 401
    assert other_device.get("/api/auth/me").status_code == 200
    assert audit_count(db_session, AuditAction.token_reuse) == 0


def test_two_refreshes_at_the_same_moment_give_one_session(lawyer_client, db_session, monkeypatch):
    """The second one starts after the first read the token but before it rotated it."""
    token = cookie(lawyer_client)
    original = auth_api.lock_user
    statuses = []

    def other_request_first(db, user_id):
        monkeypatch.setattr(auth_api, "lock_user", original)
        statuses.append(replay(token).status_code)
        return original(db, user_id)

    monkeypatch.setattr(auth_api, "lock_user", other_request_first)
    statuses.append(lawyer_client.post("/api/auth/refresh").status_code)
    assert statuses == [200, 409]
    live = db_session.scalar(select(func.count()).select_from(AuthSession).where(AuthSession.revoked_at.is_(None)))
    assert live == 1


def test_a_login_ends_after_the_maximum_age(lawyer_client, db_session):
    assert lawyer_client.post("/api/auth/refresh").status_code == 200
    rows = db_session.scalars(select(AuthSession).order_by(AuthSession.created_at)).all()
    assert rows[0].started_at == rows[1].started_at  # carried over
    live = next(row for row in rows if row.revoked_at is None)
    live.started_at = auth_api.utcnow() - timedelta(days=settings.session_max_days, seconds=1)
    db_session.commit()
    assert lawyer_client.post("/api/auth/refresh").status_code == 401


def test_reset_during_login_leaves_no_session(anon, db_session, seed, monkeypatch):
    original = auth_api.lock_user

    def reset_first(db, user_id):
        db.get(User, user_id).password_hash = "changed-meanwhile"
        db.commit()
        return original(db, user_id)

    monkeypatch.setattr(auth_api, "lock_user", reset_first)
    assert login(anon, "lawyer@example.com").status_code == 401
    assert db_session.scalar(select(func.count()).select_from(AuthSession)) == 0


# ----- guessing (A-06, A-09, A-11, A-18) -----

def test_failures_are_added_to_what_the_database_holds(anon, db_session, seed, monkeypatch):
    """Guesses counted while this one was being checked must not be written over."""
    original = auth_api.count_failure

    def others_first(db, user):
        db.execute(User.__table__.update().where(User.id == user.id)
                   .values(failed_login_count=settings.lockout_attempts - 1))
        return original(db, user)

    monkeypatch.setattr(auth_api, "count_failure", others_first)
    assert login(anon, "lawyer@example.com", "wrong-password").status_code == 401
    user = db_session.get(User, seed["lawyer"].id)
    db_session.refresh(user)
    assert user.locked_until is not None and user.failed_login_count == 0


def test_lock_set_during_the_password_check_wins(anon, db_session, monkeypatch):
    original = auth_api.verify_password

    def lock_meanwhile(password_hash, password):
        user = db_session.scalar(select(User).where(User.email == "lawyer@example.com"))
        user.locked_until = auth_api.utcnow() + timedelta(minutes=5)
        db_session.commit()
        return original(password_hash, password)

    monkeypatch.setattr(auth_api, "verify_password", lock_meanwhile)
    assert login(anon, "lawyer@example.com").status_code == 401


def test_change_password_guesses_are_counted_and_end_the_session(lawyer_client, db_session, seed):
    for _ in range(settings.lockout_attempts - 1):
        assert change(lawyer_client, current="wrong-guess").status_code == 400
    assert change(lawyer_client, current="wrong-guess").status_code == 401
    assert change(lawyer_client).status_code == 401
    assert lawyer_client.post("/api/auth/refresh").status_code == 401
    assert login(new_client(), "lawyer@example.com").status_code == 401  # locked
    assert audit_count(db_session, AuditAction.login_failure) == settings.lockout_attempts + 1


def test_login_failures_record_address_and_browser(anon, db_session, caplog, monkeypatch):
    monkeypatch.setattr(auth_api.logger, "disabled", False)  # the migration tests' logging setup turns it off
    anon.post("/api/auth/login", json={"email": "lawyer@example.com", "password": "wrong-password"},
              headers={"User-Agent": "Browser X"})
    after = db_session.scalar(select(AuditLog.after).where(AuditLog.action == AuditAction.login_failure))
    assert after == {"reason": "wrong_password", "ip_address": "testclient", "user_agent": "Browser X"}

    assert login(anon, "secret-person@example.com").status_code == 401
    assert "unknown email" in caplog.text and "secret-person" not in caplog.text


def test_an_address_is_limited_after_many_failures(anon, monkeypatch):
    monkeypatch.setattr(settings, "login_failures_per_ip", 3)
    for _ in range(5):  # successful logins do not count
        assert login(anon, "admin@example.com").status_code == 200
    assert login(anon, "nobody@example.com").status_code == 401
    assert login(anon, "admin@example.com", "wrong-password").status_code == 401
    assert replay("not-a-token").status_code == 401
    for response in (login(anon, "admin@example.com"), replay("not-a-token")):
        assert response.status_code == 429
        assert response.json()["detail"] == "Too many attempts, try again later"
        assert 0 < int(response.headers["Retry-After"]) <= 301


def test_rate_limit_forgets_old_failures_and_stays_small(monkeypatch):
    monkeypatch.setattr(settings, "login_failures_per_ip", 1)
    monkeypatch.setattr(rate_limit, "MAX_ADDRESSES", 2)
    clock = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock[0])
    assert rate_limit.take("a") == 0 and rate_limit.take("a") > 0
    clock[0] += rate_limit.WINDOW_SECONDS
    assert rate_limit.take("a") == 0
    rate_limit.take("b")
    rate_limit.take("c")
    assert list(rate_limit._failures) == ["b", "c"]


# ----- new passwords and names (A-12) -----

@pytest.mark.parametrize("password", ["Short-123", "12345678", "1234567890", "Password123", "aaaaaaaaaaaa",
                                      "New.Person@Example.com", "Name Of Person"])
def test_weak_new_passwords_are_refused(admin_client, password):
    body = {"name": "Name of person", "email": "new.person@example.com", "role": "lawyer",
            "temporary_password": password}
    response = admin_client.post("/api/users", json=body)
    assert response.status_code == 422, password
    assert response.json()["detail"][0]["loc"] == ["body", "temporary_password"]


def test_password_rules_apply_to_reset_and_change(admin_client, lawyer_client, seed):
    reset = admin_client.post(f"/api/users/{seed['lawyer'].id}/reset-password",
                              json={"temporary_password": "lawyer@example.com"})
    assert reset.status_code == 422
    assert reset.json()["detail"][0]["msg"] == "Password must not be your email or name"
    response = change(lawyer_client, new="qwertyuiop")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "new_password"]


def test_user_names_are_trimmed_and_not_blank(admin_client, seed):
    assert admin_client.post("/api/users", json={**NEW_ADMIN, "name": "   "}).status_code == 422
    assert admin_client.post("/api/users", json={**NEW_ADMIN, "name": "  ثان "}).json()["name"] == "ثان"
    assert admin_client.patch(f"/api/users/{seed['lawyer'].id}", json={"name": " "}).status_code == 422


# ----- real parallel requests: the row locks, which SQLite ignores -----

@pytest.fixture
def postgres():
    if engine.dialect.name != "postgresql":
        pytest.skip("row locks exist on PostgreSQL only")


def together(*requests):
    with ThreadPoolExecutor(len(requests)) as pool:
        return [future.result(timeout=30) for future in [pool.submit(request) for request in requests]]


def meet_before(monkeypatch, module, name, parties):
    """Make the parallel requests reach the lock at the same moment."""
    barrier = threading.Barrier(parties, timeout=10)
    original = getattr(module, name)

    def wait_then_call(*args):
        barrier.wait()
        return original(*args)

    monkeypatch.setattr(module, name, wait_then_call)


def test_parallel_wrong_logins_lock_the_account(postgres, db_session, seed):
    clients = [new_client() for _ in range(8)]
    together(*[lambda c=c: login(c, "lawyer@example.com", "wrong-password") for c in clients])
    user = db_session.get(User, seed["lawyer"].id)
    db_session.refresh(user)
    assert user.locked_until is not None


def test_two_admins_cannot_remove_each_other_at_once(postgres, admin_client, db_session, seed, monkeypatch):
    from app.api import users as users_api

    other, other_client_ = second_admin(db_session, seed)
    meet_before(monkeypatch, users_api, "lock_office", 2)
    responses = together(
        lambda: admin_client.post(f"/api/users/{other.id}/deactivate"),
        lambda: other_client_.post(f"/api/users/{seed['admin'].id}/deactivate"),
    )
    assert sorted(r.status_code for r in responses) == [200, 409]


def test_parallel_refreshes_give_one_new_session(postgres, lawyer_client, db_session, monkeypatch):
    token = cookie(lawyer_client)
    meet_before(monkeypatch, auth_api, "lock_user", 2)
    responses = together(lambda: replay(token), lambda: replay(token))
    assert sorted(r.status_code for r in responses) == [200, 409]
