import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.case import Stage
from tests.test_cases import create as create_case

STAGE = {"level": "first_instance", "court": "nablus_first_instance", "case_no": "55/2026",
         "started_on": "2026-02-01"}


def add(client, case_id, **overrides):
    response = client.post(f"/api/cases/{case_id}/stages", json={**STAGE, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_stages_need_login(anon, lawyer_client):
    case = create_case(lawyer_client)
    assert anon.get(f"/api/cases/{case['id']}/stages").status_code == 401
    assert anon.post(f"/api/cases/{case['id']}/stages", json=STAGE).status_code == 401


def test_create_and_get(lawyer_client, db_session):
    case = create_case(lawyer_client)
    stage = add(lawyer_client, case["id"])
    assert stage["status"] == "ongoing"
    assert stage["case_id"] == case["id"]
    assert stage["previous_stage_id"] is None
    assert lawyer_client.get(f"/api/stages/{stage['id']}").json()["case_no"] == "55/2026"
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(stage["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "stages"


def test_create_validation(lawyer_client):
    case = create_case(lawyer_client)
    url = f"/api/cases/{case['id']}/stages"
    assert lawyer_client.post(url, json={}).status_code == 422
    assert lawyer_client.post(url, json={**STAGE, "level": "supreme"}).status_code == 422
    assert lawyer_client.post(url, json={**STAGE, "court": "moon_court"}).status_code == 422
    assert lawyer_client.post(url, json={**STAGE, "ended_on": "2026-01-01"}).status_code == 422


def test_list_order(lawyer_client):
    case = create_case(lawyer_client)
    add(lawyer_client, case["id"], level="cassation", started_on=None)
    add(lawyer_client, case["id"], level="appeal", started_on="2026-06-01")
    add(lawyer_client, case["id"], level="first_instance", started_on="2026-01-01")
    levels = [s["level"] for s in lawyer_client.get(f"/api/cases/{case['id']}/stages").json()]
    assert levels == ["first_instance", "appeal", "cassation"]


def test_previous_stage_must_be_same_case(lawyer_client, other_client):
    case = create_case(lawyer_client)
    other_case = create_case(lawyer_client, internal_no="2026/002")
    first = add(lawyer_client, case["id"])
    elsewhere = add(lawyer_client, other_case["id"])
    url = f"/api/cases/{case['id']}/stages"

    appeal = add(lawyer_client, case["id"], level="appeal", previous_stage_id=first["id"])
    assert appeal["previous_stage_id"] == first["id"]
    assert lawyer_client.post(url, json={**STAGE, "previous_stage_id": elsewhere["id"]}).status_code == 422
    assert lawyer_client.post(url, json={**STAGE, "previous_stage_id": str(uuid.uuid4())}).status_code == 422
    assert lawyer_client.patch(f"/api/stages/{first['id']}",
                               json={"previous_stage_id": first["id"]}).status_code == 422

    foreign_case = create_case(other_client)
    foreign = add(other_client, foreign_case["id"])
    assert lawyer_client.post(url, json={**STAGE, "previous_stage_id": foreign["id"]}).status_code == 422


def test_deleted_stage_cannot_be_previous(lawyer_client):
    case = create_case(lawyer_client)
    first = add(lawyer_client, case["id"])
    lawyer_client.delete(f"/api/stages/{first['id']}")
    url = f"/api/cases/{case['id']}/stages"
    assert lawyer_client.post(url, json={**STAGE, "previous_stage_id": first["id"]}).status_code == 422


def test_deleting_a_previous_stage_is_allowed(lawyer_client):
    case = create_case(lawyer_client)
    first = add(lawyer_client, case["id"])
    appeal = add(lawyer_client, case["id"], level="appeal", previous_stage_id=first["id"])
    assert lawyer_client.delete(f"/api/stages/{first['id']}").status_code == 204
    assert lawyer_client.get(f"/api/stages/{appeal['id']}").json()["previous_stage_id"] == first["id"]


def test_patch_checks_combined_dates(lawyer_client, db_session):
    case = create_case(lawyer_client)
    stage = add(lawyer_client, case["id"])
    url = f"/api/stages/{stage['id']}"
    assert lawyer_client.patch(url, json={"ended_on": "2026-01-15"}).status_code == 422
    response = lawyer_client.patch(url, json={"ended_on": "2026-05-01", "status": "ended"})
    assert response.status_code == 200 and response.json()["status"] == "ended"
    assert lawyer_client.patch(url, json={"started_on": "2026-06-01"}).status_code == 422
    assert lawyer_client.patch(url, json={"level": None}).status_code == 422

    update = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(stage["id"]), AuditLog.action == AuditAction.update))
    assert update.after == {"ended_on": "2026-05-01", "status": "ended"}


def test_other_office_gets_404(lawyer_client, other_client):
    case = create_case(lawyer_client)
    stage = add(lawyer_client, case["id"])
    url = f"/api/stages/{stage['id']}"
    assert other_client.get(f"/api/cases/{case['id']}/stages").status_code == 404
    assert other_client.post(f"/api/cases/{case['id']}/stages", json=STAGE).status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"case_no": "x"}).status_code == 404
    assert other_client.delete(url).status_code == 404


def test_soft_delete_keeps_the_row(lawyer_client, db_session):
    case = create_case(lawyer_client)
    stage = add(lawyer_client, case["id"])
    assert lawyer_client.delete(f"/api/stages/{stage['id']}").status_code == 204
    assert lawyer_client.get(f"/api/stages/{stage['id']}").status_code == 404
    assert lawyer_client.get(f"/api/cases/{case['id']}/stages").json() == []
    row = db_session.get(Stage, uuid.UUID(stage["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None


def test_deleted_case_hides_its_stages(lawyer_client):
    case = create_case(lawyer_client)
    stage = add(lawyer_client, case["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/stages/{stage['id']}").status_code == 404
    assert lawyer_client.get(f"/api/cases/{case['id']}/stages").status_code == 404


def test_current_stage_on_case(lawyer_client):
    case = create_case(lawyer_client)
    url = f"/api/cases/{case['id']}"
    assert lawyer_client.get(url).json()["current_stage"] is None

    first = add(lawyer_client, case["id"], started_on="2026-01-01")
    assert lawyer_client.get(url).json()["current_stage"]["id"] == first["id"]

    appeal = add(lawyer_client, case["id"], level="appeal", court="court_of_appeal", started_on="2026-06-01")
    current = lawyer_client.get(url).json()["current_stage"]
    assert current == {"id": appeal["id"], "level": "appeal", "court": "court_of_appeal",
                       "case_no": "55/2026", "started_on": "2026-06-01"}

    lawyer_client.patch(f"/api/stages/{appeal['id']}", json={"status": "ended"})
    assert lawyer_client.get(url).json()["current_stage"]["id"] == first["id"]

    lawyer_client.delete(f"/api/stages/{first['id']}")
    assert lawyer_client.get(url).json()["current_stage"] is None


def test_current_stage_in_case_list(lawyer_client):
    with_stage = create_case(lawyer_client)
    create_case(lawyer_client, internal_no="2026/002")
    stage = add(lawyer_client, with_stage["id"])
    by_id = {c["id"]: c["current_stage"] for c in lawyer_client.get("/api/cases").json()}
    assert by_id[with_stage["id"]]["id"] == stage["id"]
    assert list(by_id.values()).count(None) == 1
