import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog

URL = "/api/lists"


def add(client, name, kind="expense_category"):
    response = client.post(URL, json={"kind": kind, "name": name})
    assert response.status_code == 201, response.text
    return response.json()


def test_lists_need_login(anon):
    assert anon.get(URL).status_code == 401
    assert anon.post(URL, json={"kind": "expense_category", "name": "إيجار"}).status_code == 401


def test_only_admins_change_lists(admin_client, lawyer_client):
    item = add(admin_client, "إيجار")
    assert lawyer_client.get(URL).status_code == 200
    assert lawyer_client.post(URL, json={"kind": "expense_category", "name": "صيانة"}).status_code == 403
    assert lawyer_client.patch(f"{URL}/{item['id']}", json={"name": "أجرة"}).status_code == 403
    assert lawyer_client.delete(f"{URL}/{item['id']}").status_code == 403


def test_create_list_and_kind_filter(admin_client, db_session):
    rent = add(admin_client, "  إيجار  ")
    assert rent["name"] == "إيجار" and rent["kind"] == "expense_category"
    add(admin_client, "صيانة")
    contracts = add(admin_client, "عقود", kind="attachment_category")
    names = [i["name"] for i in admin_client.get(f"{URL}?kind=expense_category").json()]
    assert names == sorted(["إيجار", "صيانة"])
    assert [i["id"] for i in admin_client.get(f"{URL}?kind=attachment_category").json()] == [contracts["id"]]
    assert len(admin_client.get(URL).json()) == 3
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(rent["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "lists"


def test_validation_and_duplicates(admin_client):
    add(admin_client, "إيجار")
    assert admin_client.post(URL, json={"kind": "expense_category", "name": "إيجار"}).status_code == 409
    assert add(admin_client, "إيجار", kind="attachment_category")["kind"] == "attachment_category"
    assert admin_client.post(URL, json={"kind": "expense_category", "name": "  "}).status_code == 422
    assert admin_client.post(URL, json={"kind": "court", "name": "بداية"}).status_code == 422
    assert admin_client.get(f"{URL}?kind=court").status_code == 422


def test_rename(admin_client, db_session):
    rent = add(admin_client, "إيجار")
    add(admin_client, "صيانة")
    url = f"{URL}/{rent['id']}"
    assert admin_client.patch(url, json={"name": "صيانة"}).status_code == 409
    assert admin_client.patch(url, json={"name": "إيجار"}).status_code == 200
    renamed = admin_client.patch(url, json={"name": "إيجار المكتب"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "إيجار المكتب"
    updates = db_session.scalars(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(rent["id"]), AuditLog.action == AuditAction.update)).all()
    assert len(updates) == 1 and updates[0].after == {"name": "إيجار المكتب"}


def test_delete_hides_and_frees_the_name(admin_client):
    rent = add(admin_client, "إيجار")
    assert admin_client.delete(f"{URL}/{rent['id']}").status_code == 204
    assert admin_client.get(URL).json() == []
    assert admin_client.patch(f"{URL}/{rent['id']}", json={"name": "x"}).status_code == 404
    assert admin_client.delete(f"{URL}/{rent['id']}").status_code == 404
    assert add(admin_client, "إيجار")["id"] != rent["id"]


def test_other_office_cannot_see_or_change(admin_client, other_client):
    rent = add(admin_client, "إيجار")
    assert other_client.get(URL).json() == []
    assert other_client.patch(f"{URL}/{rent['id']}", json={"name": "x"}).status_code == 404
    assert other_client.delete(f"{URL}/{rent['id']}").status_code == 404
    assert add(other_client, "إيجار")["id"] != rent["id"]
