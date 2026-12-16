import hashlib
import uuid
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.models.audit import AuditAction, AuditLog
from app.models.shared import Attachment
from tests.test_cases import create as create_case
from tests.test_clients import create as create_person
from tests.test_lists import add as add_category

PDF = b"%PDF-1.4 test content"


def upload(client, url="/api/attachments", name="لائحة الدعوى.pdf", content=PDF,
           content_type="application/pdf", data=None):
    return client.post(url, files={"file": (name, content, content_type)}, data=data or {})


def add(client, url="/api/attachments", **kwargs):
    response = upload(client, url, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()


def stored_path(db, attachment_id) -> Path:
    attachment = db.get(Attachment, uuid.UUID(attachment_id))
    return Path(settings.storage_dir) / attachment.storage_key


def test_attachments_need_login(anon, lawyer_client):
    item = add(lawyer_client)
    assert anon.get("/api/attachments").status_code == 401
    assert upload(anon).status_code == 401
    assert anon.get(f"/api/attachments/{item['id']}/file").status_code == 401


def test_upload_general_document(lawyer_client, db_session, seed):
    item = add(lawyer_client)
    assert item["matter_id"] is None and item["client_id"] is None
    assert item["name"] == "لائحة الدعوى.pdf" and item["mime_type"] == "application/pdf"
    assert item["size_bytes"] == len(PDF) and item["sha256"] == hashlib.sha256(PDF).hexdigest()
    assert item["created_by"] == str(seed["lawyer"].id) and item["uploaded_by_name"] == "lawyer"
    path = stored_path(db_session, item["id"])
    assert path.read_bytes() == PDF
    assert path.name == item["id"] and path.parent.name == str(seed["office"].id)
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(item["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "s_attach"


def test_upload_to_file_and_client(lawyer_client):
    case = create_case(lawyer_client)
    person = create_person(lawyer_client)
    first = add(lawyer_client, f"/api/matters/{case['id']}/attachments", name="وكالة.pdf")
    second = add(lawyer_client, data={"matter_id": case["id"]}, name="بينات.jpg", content_type="image/jpeg")
    assert first["matter_id"] == case["id"] and second["mime_type"] == "image/jpeg"
    assert second["matter_title"] == case["title"] and second["matter_type"] == "case"
    listed = lawyer_client.get(f"/api/matters/{case['id']}/attachments").json()
    assert {x["id"] for x in listed} == {first["id"], second["id"]}
    card = add(lawyer_client, f"/api/clients/{person['id']}/attachments", name="هوية.png", content_type="image/png")
    assert card["client_id"] == person["id"]
    assert [x["id"] for x in lawyer_client.get(f"/api/clients/{person['id']}/attachments").json()] == [card["id"]]
    assert lawyer_client.get("/api/attachments?q=هوية").json()[0]["client_name"] == person["name"]
    both = upload(lawyer_client, data={"matter_id": case["id"], "client_id": person["id"]})
    assert both.status_code == 422
    assert upload(lawyer_client, f"/api/matters/{uuid.uuid4()}/attachments").status_code == 404
    assert upload(lawyer_client, f"/api/clients/{uuid.uuid4()}/attachments").status_code == 404


def test_file_type_and_name_rules(lawyer_client, db_session):
    assert upload(lawyer_client, name="setup.exe").status_code == 415
    assert upload(lawyer_client, name="page.html", content_type="application/pdf").status_code == 415
    assert upload(lawyer_client, name="no-extension").status_code == 415
    assert upload(lawyer_client, content=b"").status_code == 422
    trusted = add(lawyer_client, name="report.PDF", content_type="text/html")
    assert trusted["mime_type"] == "application/pdf"
    sneaky = add(lawyer_client, name="../../etc/evil.pdf")
    assert sneaky["name"] == "evil.pdf"
    path = stored_path(db_session, sneaky["id"])
    assert path.parent.parent == Path(settings.storage_dir) and path.name == sneaky["id"]
    named = add(lawyer_client, data={"name": "  لائحة جوابية.pdf  "})
    assert named["name"] == "لائحة جوابية.pdf"


def test_size_limit(lawyer_client, monkeypatch, seed):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    assert upload(lawyer_client, content=b"x" * (1024 * 1024)).status_code == 201
    response = upload(lawyer_client, content=b"x" * (1024 * 1024 + 1))
    assert response.status_code == 413
    folder = Path(settings.storage_dir) / str(seed["office"].id)
    assert not [f for f in folder.iterdir() if f.name.endswith(".part")]
    assert len(lawyer_client.get("/api/attachments").json()) == 1


def test_download(lawyer_client):
    pdf = add(lawyer_client)
    response = lawyer_client.get(f"/api/attachments/{pdf['id']}/file")
    assert response.status_code == 200 and response.content == PDF
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("attachment;")
    assert "filename*=utf-8''" in response.headers["content-disposition"]
    assert response.headers["x-content-type-options"] == "nosniff"
    inline = lawyer_client.get(f"/api/attachments/{pdf['id']}/file?inline=true")
    assert inline.headers["content-disposition"].startswith("inline;")
    word = add(lawyer_client, name="عقد.docx", content=b"PK fake docx")
    forced = lawyer_client.get(f"/api/attachments/{word['id']}/file?inline=true")
    assert forced.headers["content-disposition"].startswith("attachment;")
    text = add(lawyer_client, name="ملاحظات.txt", content="ملاحظة".encode())
    assert lawyer_client.get(f"/api/attachments/{text['id']}/file").headers["content-type"] == "text/plain; charset=utf-8"


def test_missing_stored_file(lawyer_client, db_session):
    item = add(lawyer_client)
    stored_path(db_session, item["id"]).unlink()
    assert lawyer_client.get(f"/api/attachments/{item['id']}/file").status_code == 410


def test_rename_and_category(admin_client, lawyer_client, db_session):
    pleadings = add_category(admin_client, "لوائح", kind="attachment_category")
    rent = add_category(admin_client, "إيجار")
    item = add(lawyer_client, data={"category_id": pleadings["id"]})
    assert item["category_name"] == "لوائح"
    assert upload(lawyer_client, data={"category_id": rent["id"]}).status_code == 422
    url = f"/api/attachments/{item['id']}"
    renamed = lawyer_client.patch(url, json={"name": "اللائحة المعدلة", "category_id": None})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "اللائحة المعدلة" and renamed.json()["category_name"] is None
    disposition = lawyer_client.get(f"{url}/file").headers["content-disposition"]
    assert disposition.endswith(".pdf")
    assert lawyer_client.patch(url, json={"name": "a/b.pdf"}).json()["name"] == "b.pdf"
    assert lawyer_client.patch(url, json={"name": "/"}).status_code == 422
    assert lawyer_client.patch(url, json={"name": None}).status_code == 422
    assert lawyer_client.patch(url, json={"category_id": rent["id"]}).status_code == 422
    assert lawyer_client.patch(url, json={"matter_id": str(uuid.uuid4())}).json()["matter_id"] is None
    updates = db_session.scalars(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(item["id"]), AuditLog.action == AuditAction.update)).all()
    assert len(updates) == 2


def test_list_filters(admin_client, lawyer_client):
    pleadings = add_category(admin_client, "لوائح", kind="attachment_category")
    case = create_case(lawyer_client)
    person = create_person(lawyer_client)
    general = add(lawyer_client, name="عقد إيجار المكتب.pdf")
    on_case = add(lawyer_client, data={"matter_id": case["id"], "category_id": pleadings["id"]})
    on_client = add(lawyer_client, f"/api/clients/{person['id']}/attachments", name="هوية.pdf")
    ids = lambda query="": {x["id"] for x in lawyer_client.get(f"/api/attachments{query}").json()}
    assert ids() == {general["id"], on_case["id"], on_client["id"]}
    assert ids("?scope=office") == {general["id"]}
    assert ids("?scope=matters") == {on_case["id"]}
    assert ids("?scope=clients") == {on_client["id"]}
    assert ids(f"?matter_id={case['id']}") == {on_case["id"]}
    assert ids(f"?client_id={person['id']}") == {on_client["id"]}
    assert ids(f"?category_id={pleadings['id']}") == {on_case["id"]}
    assert ids("?q=إيجار") == {general["id"]}
    assert lawyer_client.get("/api/attachments?scope=nowhere").status_code == 422


def test_delete_keeps_the_stored_file(lawyer_client, db_session):
    item = add(lawyer_client)
    url = f"/api/attachments/{item['id']}"
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    assert lawyer_client.get(f"{url}/file").status_code == 404
    assert lawyer_client.delete(url).status_code == 404
    assert stored_path(db_session, item["id"]).exists()
    audit = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(item["id"]), AuditLog.action == AuditAction.delete))
    assert audit is not None


def test_deleted_owner_hides_attachments(lawyer_client):
    case = create_case(lawyer_client)
    person = create_person(lawyer_client)
    on_case = add(lawyer_client, f"/api/matters/{case['id']}/attachments")
    on_client = add(lawyer_client, f"/api/clients/{person['id']}/attachments")
    lawyer_client.delete(f"/api/cases/{case['id']}")
    lawyer_client.delete(f"/api/clients/{person['id']}")
    for item in (on_case, on_client):
        assert lawyer_client.get(f"/api/attachments/{item['id']}").status_code == 404
        assert lawyer_client.get(f"/api/attachments/{item['id']}/file").status_code == 404
    assert lawyer_client.get("/api/attachments").json() == []


def test_other_office_cannot_see_or_change(lawyer_client, other_client):
    case = create_case(lawyer_client)
    person = create_person(lawyer_client)
    item = add(lawyer_client, f"/api/matters/{case['id']}/attachments")
    url = f"/api/attachments/{item['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.get(f"{url}/file").status_code == 404
    assert other_client.patch(url, json={"name": "x.pdf"}).status_code == 404
    assert other_client.delete(url).status_code == 404
    assert other_client.get("/api/attachments").json() == []
    assert upload(other_client, f"/api/matters/{case['id']}/attachments").status_code == 404
    assert upload(other_client, f"/api/clients/{person['id']}/attachments").status_code == 404
    assert upload(other_client, data={"matter_id": case["id"]}).status_code == 404
