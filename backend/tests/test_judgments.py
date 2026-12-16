import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.case import Judgment
from tests.test_cases import create as create_case
from tests.test_stages import add as add_stage

JUDGMENT = {"kind": "judgment", "issued_on": "2026-07-30", "result": "لصالح الموكل"}


def add(client, stage_id, **overrides):
    response = client.post(f"/api/stages/{stage_id}/judgments", json={**JUDGMENT, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def stage_of(client):
    case = create_case(client)
    return case, add_stage(client, case["id"])


def test_judgments_need_login(anon, lawyer_client):
    _, stage = stage_of(lawyer_client)
    assert anon.get(f"/api/stages/{stage['id']}/judgments").status_code == 401
    assert anon.post(f"/api/stages/{stage['id']}/judgments", json=JUDGMENT).status_code == 401


def test_create_get_and_list_order(lawyer_client, db_session):
    _, stage = stage_of(lawyer_client)
    later = add(lawyer_client, stage["id"], issued_on="2026-09-01", kind="decision")
    first = add(lawyer_client, stage["id"])
    assert first["stage_id"] == stage["id"]
    assert lawyer_client.get(f"/api/judgments/{first['id']}").json()["result"] == "لصالح الموكل"
    ids = [j["id"] for j in lawyer_client.get(f"/api/stages/{stage['id']}/judgments").json()]
    assert ids == [first["id"], later["id"]]
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(first["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "judgments"


def test_create_validation(lawyer_client):
    _, stage = stage_of(lawyer_client)
    url = f"/api/stages/{stage['id']}/judgments"
    assert lawyer_client.post(url, json={"kind": "judgment"}).status_code == 422
    assert lawyer_client.post(url, json={**JUDGMENT, "kind": "opinion"}).status_code == 422
    assert lawyer_client.post(url, json={**JUDGMENT, "notified_on": "2026-07-01"}).status_code == 422
    assert add(lawyer_client, stage["id"], notified_on="2026-08-05")["notified_on"] == "2026-08-05"


def test_patch_checks_combined_dates(lawyer_client, db_session):
    _, stage = stage_of(lawyer_client)
    judgment = add(lawyer_client, stage["id"], notified_on="2026-08-05")
    url = f"/api/judgments/{judgment['id']}"
    assert lawyer_client.patch(url, json={"issued_on": "2026-08-10"}).status_code == 422
    assert lawyer_client.patch(url, json={"kind": None}).status_code == 422
    response = lawyer_client.patch(url, json={"result": "رد الدعوى"})
    assert response.status_code == 200 and response.json()["result"] == "رد الدعوى"
    update = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(judgment["id"]), AuditLog.action == AuditAction.update))
    assert update.before == {"result": "لصالح الموكل"}


def test_other_office_gets_404(lawyer_client, other_client):
    _, stage = stage_of(lawyer_client)
    judgment = add(lawyer_client, stage["id"])
    url = f"/api/judgments/{judgment['id']}"
    assert other_client.get(f"/api/stages/{stage['id']}/judgments").status_code == 404
    assert other_client.post(f"/api/stages/{stage['id']}/judgments", json=JUDGMENT).status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"result": "x"}).status_code == 404
    assert other_client.delete(url).status_code == 404


def test_soft_delete_keeps_the_row(lawyer_client, db_session):
    _, stage = stage_of(lawyer_client)
    judgment = add(lawyer_client, stage["id"])
    assert lawyer_client.delete(f"/api/judgments/{judgment['id']}").status_code == 204
    assert lawyer_client.get(f"/api/judgments/{judgment['id']}").status_code == 404
    assert lawyer_client.get(f"/api/stages/{stage['id']}/judgments").json() == []
    row = db_session.get(Judgment, uuid.UUID(judgment["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None


def test_deleted_stage_or_case_hides_judgments(lawyer_client):
    case, stage = stage_of(lawyer_client)
    judgment = add(lawyer_client, stage["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/judgments/{judgment['id']}").status_code == 404
    assert lawyer_client.get(f"/api/stages/{stage['id']}/judgments").status_code == 404


def test_judgment_changes_nothing_else(lawyer_client):
    case, stage = stage_of(lawyer_client)
    add(lawyer_client, stage["id"])
    assert lawyer_client.get(f"/api/stages/{stage['id']}").json()["status"] == "ongoing"
    assert lawyer_client.get(f"/api/cases/{case['id']}").json()["current_stage"]["id"] == stage["id"]
