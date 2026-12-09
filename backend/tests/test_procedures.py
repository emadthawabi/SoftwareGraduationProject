import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.shared import Procedure
from tests.test_cases import create as create_case
from tests.test_stages import add as add_stage

PROCEDURE = {"text": "قيد الدعوى وتسجيلها", "done_on": "2026-01-15"}


def add(client, matter_id, **overrides):
    response = client.post(f"/api/matters/{matter_id}/procedures", json={**PROCEDURE, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_procedures_need_login(anon, lawyer_client):
    case = create_case(lawyer_client)
    assert anon.get(f"/api/matters/{case['id']}/procedures").status_code == 401
    assert anon.post(f"/api/matters/{case['id']}/procedures", json=PROCEDURE).status_code == 401


def test_create_list_order_and_audit(lawyer_client, db_session):
    case = create_case(lawyer_client)
    later = add(lawyer_client, case["id"], text="تبليغ", done_on="2026-02-03")
    first = add(lawyer_client, case["id"])
    assert first["matter_id"] == case["id"] and first["stage_id"] is None
    ids = [p["id"] for p in lawyer_client.get(f"/api/matters/{case['id']}/procedures").json()]
    assert ids == [first["id"], later["id"]]
    assert lawyer_client.get(f"/api/procedures/{first['id']}").json()["text"] == PROCEDURE["text"]
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(first["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "s_proc"


def test_create_validation(lawyer_client):
    case = create_case(lawyer_client)
    url = f"/api/matters/{case['id']}/procedures"
    assert lawyer_client.post(url, json={"text": "بدون تاريخ"}).status_code == 422
    assert lawyer_client.post(url, json={"done_on": "2026-01-15"}).status_code == 422
    assert lawyer_client.post(url, json={**PROCEDURE, "text": "  "}).status_code == 422


def test_stage_must_belong_to_this_case(lawyer_client):
    case = create_case(lawyer_client)
    other_case = create_case(lawyer_client, internal_no="2026/002")
    stage = add_stage(lawyer_client, case["id"])
    elsewhere = add_stage(lawyer_client, other_case["id"])
    assert add(lawyer_client, case["id"], stage_id=stage["id"])["stage_id"] == stage["id"]
    url = f"/api/matters/{case['id']}/procedures"
    assert lawyer_client.post(url, json={**PROCEDURE, "stage_id": elsewhere["id"]}).status_code == 422
    procedure = add(lawyer_client, case["id"])
    assert lawyer_client.patch(f"/api/procedures/{procedure['id']}",
                               json={"stage_id": elsewhere["id"]}).status_code == 422


def test_patch(lawyer_client, db_session):
    case = create_case(lawyer_client)
    procedure = add(lawyer_client, case["id"])
    url = f"/api/procedures/{procedure['id']}"
    response = lawyer_client.patch(url, json={"done_on": "2026-01-20"})
    assert response.status_code == 200 and response.json()["done_on"] == "2026-01-20"
    assert lawyer_client.patch(url, json={"done_on": None}).status_code == 422
    update = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(procedure["id"]), AuditLog.action == AuditAction.update))
    assert update.after == {"done_on": "2026-01-20"}


def test_other_office_deleted_file_and_soft_delete(lawyer_client, other_client, db_session):
    case = create_case(lawyer_client)
    procedure = add(lawyer_client, case["id"])
    url = f"/api/procedures/{procedure['id']}"
    assert other_client.get(f"/api/matters/{case['id']}/procedures").status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"text": "x"}).status_code == 404

    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    row = db_session.get(Procedure, uuid.UUID(procedure["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None

    kept = add(lawyer_client, case["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/procedures/{kept['id']}").status_code == 404
    assert lawyer_client.get(f"/api/matters/{case['id']}/procedures").status_code == 404
