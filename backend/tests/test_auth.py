from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import settings
from app.models.audit import AuditAction, AuditLog
from app.models.office import AuthSession, User
from tests.conftest import PASSWORD, login, new_client


def cookie(client, name):
    return next(c.value for c in client.cookies.jar if c.name == name)


def test_login_sets_cookies_and_me_works(anon):
    response = login(anon, "ADMIN@example.com ")
    assert response.status_code == 200
    assert response.json()["email"] == "admin@example.com"
    assert "password_hash" not in response.json()
    set_cookie = response.headers.get_list("set-cookie")
    assert any(h.startswith("access_token=") and "HttpOnly" in h and "Secure" in h
               and "SameSite=strict" in h for h in set_cookie)
    assert any(h.startswith("refresh_token=") and "Path=/api/auth" in h for h in set_cookie)
    assert anon.get("/api/auth/me").json()["role"] == "admin"


def test_me_without_cookie_is_401(anon):
    assert anon.get("/api/auth/me").status_code == 401


def test_wrong_password_and_unknown_email_look_the_same(anon):
    wrong = login(anon, "admin@example.com", "wrong-password")
    unknown = login(anon, "nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_login_validation_is_422(anon):
    assert anon.post("/api/auth/login", json={"email": "admin@example.com"}).status_code == 422


def test_lockout_after_too_many_failures(anon, db_session):
    for _ in range(settings.lockout_attempts):
        assert login(anon, "lawyer@example.com", "wrong-password").status_code == 401
    assert login(anon, "lawyer@example.com").status_code == 401

    user = db_session.scalar(select(User).where(User.email == "lawyer@example.com"))
    db_session.refresh(user)
    assert user.locked_until is not None
    user.locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    assert login(anon, "lawyer@example.com").status_code == 200


def test_deactivated_user_cannot_login(anon, db_session, seed):
    user = db_session.get(User, seed["lawyer"].id)
    user.is_active = False
    db_session.commit()
    assert login(anon, "lawyer@example.com").status_code == 401


def test_login_events_are_audited(anon, db_session, seed):
    login(anon, "lawyer@example.com", "wrong-password")
    login(anon, "lawyer@example.com")
    actions = db_session.scalars(
        select(AuditLog.action).where(AuditLog.record_id == seed["lawyer"].id).order_by(AuditLog.at)
    ).all()
    assert AuditAction.login_failure in actions
    assert AuditAction.login_success in actions


def test_refresh_rotates_and_reuse_logs_out_everywhere(lawyer_client, monkeypatch):
    monkeypatch.setattr(settings, "refresh_grace_seconds", 0)
    old_refresh = cookie(lawyer_client, "refresh_token")
    response = lawyer_client.post("/api/auth/refresh")
    assert response.status_code == 200
    new_refresh = cookie(lawyer_client, "refresh_token")
    assert new_refresh != old_refresh

    thief = new_client()
    reuse = thief.post("/api/auth/refresh", headers={"Cookie": f"refresh_token={old_refresh}"})
    assert reuse.status_code == 401

    assert lawyer_client.post("/api/auth/refresh").status_code == 401


def test_refresh_without_cookie_is_401(anon):
    assert anon.post("/api/auth/refresh").status_code == 401


def test_logout_revokes_session(lawyer_client, db_session, seed):
    refresh = cookie(lawyer_client, "refresh_token")
    assert lawyer_client.post("/api/auth/logout").status_code == 204
    other = new_client()
    assert other.post("/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh}"}).status_code == 401
    sessions = db_session.scalars(select(AuthSession).where(AuthSession.user_id == seed["lawyer"].id)).all()
    assert sessions and all(s.revoked_at is not None for s in sessions)


def test_must_change_password_blocks_until_changed(admin_client):
    created = admin_client.post("/api/users", json={
        "name": "مدير جديد", "email": "new-admin@example.com", "role": "admin",
        "temporary_password": "Temporary-123",
    })
    assert created.status_code == 201

    client = new_client()
    assert login(client, "new-admin@example.com", "Temporary-123").json()["must_change_password"] is True
    blocked = client.get("/api/users")
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "Password change required"
    assert client.get("/api/auth/me").status_code == 200

    changed = client.post("/api/auth/change-password", json={
        "current_password": "Temporary-123", "new_password": "Brand-new-456",
    })
    assert changed.status_code == 200
    assert changed.json()["must_change_password"] is False
    assert client.get("/api/users").status_code == 200

    assert login(new_client(), "new-admin@example.com", "Temporary-123").status_code == 401
    assert login(new_client(), "new-admin@example.com", "Brand-new-456").status_code == 200


def test_change_password_rules(lawyer_client):
    wrong = lawyer_client.post("/api/auth/change-password",
                               json={"current_password": "nope", "new_password": "Brand-new-456"})
    assert wrong.status_code == 400
    same = lawyer_client.post("/api/auth/change-password",
                              json={"current_password": PASSWORD, "new_password": PASSWORD})
    assert same.status_code == 400
    short = lawyer_client.post("/api/auth/change-password",
                               json={"current_password": PASSWORD, "new_password": "short"})
    assert short.status_code == 422


def test_change_password_needs_login(anon):
    response = anon.post("/api/auth/change-password",
                         json={"current_password": PASSWORD, "new_password": "Brand-new-456"})
    assert response.status_code == 401
