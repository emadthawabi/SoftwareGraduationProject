import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.office import User
from tests.conftest import login, new_client

NEW_USER = {"name": "سكرتيرة", "email": "Sec@Example.com", "role": "secretary",
            "temporary_password": "Temporary-123"}


def test_users_need_login(anon):
    assert anon.get("/api/users").status_code == 401
    assert anon.post("/api/users", json=NEW_USER).status_code == 401


def test_users_are_admin_only(lawyer_client):
    response = lawyer_client.get("/api/users")
    assert response.status_code == 403
    assert response.json()["detail"] == "Admin only"


def test_list_only_shows_own_office(admin_client):
    emails = {u["email"] for u in admin_client.get("/api/users").json()}
    assert emails == {"admin@example.com", "lawyer@example.com"}
    assert [u["email"] for u in admin_client.get("/api/users?q=law").json()] == ["lawyer@example.com"]
    assert admin_client.get("/api/users?limit=500").status_code == 422


def test_create_user(admin_client, db_session, seed):
    response = admin_client.post("/api/users", json=NEW_USER)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "sec@example.com"
    assert body["must_change_password"] is True
    assert "password_hash" not in body and "office_id" not in body

    user = db_session.get(User, uuid.UUID(body["id"]))
    assert user.office_id == seed["office"].id
    assert user.created_by == seed["admin"].id
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == user.id))
    assert audit.action == AuditAction.create
    assert "password_hash" not in audit.after


def test_create_user_validation(admin_client):
    assert admin_client.post("/api/users", json={**NEW_USER, "email": "not-an-email"}).status_code == 422
    assert admin_client.post("/api/users", json={**NEW_USER, "role": "boss"}).status_code == 422
    assert admin_client.post("/api/users", json={**NEW_USER, "temporary_password": "short"}).status_code == 422


def test_office_id_in_body_is_ignored(admin_client, seed):
    response = admin_client.post("/api/users", json={**NEW_USER, "office_id": str(seed["other_office"].id)})
    assert response.status_code == 201
    emails = {u["email"] for u in admin_client.get("/api/users").json()}
    assert "sec@example.com" in emails


def test_duplicate_email_is_409_even_across_offices(admin_client):
    assert admin_client.post("/api/users", json={**NEW_USER, "email": "LAWYER@example.com"}).status_code == 409
    assert admin_client.post("/api/users", json={**NEW_USER, "email": "other@example.com"}).status_code == 409


def test_other_office_user_is_404(admin_client, seed):
    other_id = seed["other_admin"].id
    assert admin_client.get(f"/api/users/{other_id}").status_code == 404
    assert admin_client.patch(f"/api/users/{other_id}", json={"name": "x"}).status_code == 404
    assert admin_client.post(f"/api/users/{other_id}/deactivate").status_code == 404
    assert admin_client.post(f"/api/users/{other_id}/reset-password",
                             json={"temporary_password": "Temporary-123"}).status_code == 404


def test_patch_user(admin_client, seed):
    lawyer_id = seed["lawyer"].id
    response = admin_client.patch(f"/api/users/{lawyer_id}", json={"phone": "0599000000", "license_no": "123"})
    assert response.status_code == 200
    assert response.json()["phone"] == "0599000000"
    assert response.json()["name"] == "lawyer"
    assert admin_client.patch(f"/api/users/{lawyer_id}", json={"name": None}).status_code == 422
    assert admin_client.patch(f"/api/users/{seed['admin'].id}", json={"role": "lawyer"}).status_code == 400


def test_deactivate_revokes_sessions_and_activate_restores(admin_client, lawyer_client, seed):
    lawyer_id = seed["lawyer"].id
    response = admin_client.post(f"/api/users/{lawyer_id}/deactivate")
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert lawyer_client.post("/api/auth/refresh").status_code == 401
    assert login(new_client(), "lawyer@example.com").status_code == 401

    assert admin_client.post(f"/api/users/{lawyer_id}/activate").json()["is_active"] is True
    assert login(new_client(), "lawyer@example.com").status_code == 200


def test_admin_cannot_deactivate_self(admin_client, seed):
    assert admin_client.post(f"/api/users/{seed['admin'].id}/deactivate").status_code == 400


def test_reset_password(admin_client, lawyer_client, seed):
    lawyer_id = seed["lawyer"].id
    response = admin_client.post(f"/api/users/{lawyer_id}/reset-password",
                                 json={"temporary_password": "Temporary-123"})
    assert response.status_code == 200
    assert response.json()["must_change_password"] is True
    assert lawyer_client.post("/api/auth/refresh").status_code == 401
    assert login(new_client(), "lawyer@example.com", "Temporary-123").status_code == 200


def test_unknown_user_id_is_404_and_bad_id_is_422(admin_client):
    assert admin_client.get("/api/users/00000000-0000-0000-0000-000000000000").status_code == 404
    assert admin_client.get("/api/users/not-a-uuid").status_code == 422
