import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.case import CaseOpponent
from tests.test_cases import create as create_case

OPPONENT = {"name": "سامي يوسف", "address": "رام الله"}


def add(client, case_id, **overrides):
    response = client.post(f"/api/cases/{case_id}/opponents", json={**OPPONENT, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_opponents_need_login(anon, lawyer_client):
    case = create_case(lawyer_client)
    assert anon.get(f"/api/cases/{case['id']}/opponents").status_code == 401
    assert anon.post(f"/api/cases/{case['id']}/opponents", json=OPPONENT).status_code == 401


def test_create_and_list(lawyer_client, db_session):
    case = create_case(lawyer_client)
    other_case = create_case(lawyer_client, internal_no="2026/002")
    add(lawyer_client, case["id"], name="ب")
    first = add(lawyer_client, case["id"], name="أ")
    add(lawyer_client, other_case["id"], name="ج")
    assert first["case_id"] == case["id"]
    names = [o["name"] for o in lawyer_client.get(f"/api/cases/{case['id']}/opponents").json()]
    assert names == ["أ", "ب"]
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(first["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "case_opps"


def test_create_validation(lawyer_client):
    case = create_case(lawyer_client)
    url = f"/api/cases/{case['id']}/opponents"
    assert lawyer_client.post(url, json={}).status_code == 422
    assert lawyer_client.post(url, json={"name": "  "}).status_code == 422
    assert lawyer_client.post(url, json={"name": "x" * 201}).status_code == 422


def test_unknown_or_other_office_case_is_404(lawyer_client, other_client):
    case = create_case(lawyer_client)
    assert other_client.get(f"/api/cases/{case['id']}/opponents").status_code == 404
    assert other_client.post(f"/api/cases/{case['id']}/opponents", json=OPPONENT).status_code == 404
    assert lawyer_client.get(f"/api/cases/{uuid.uuid4()}/opponents").status_code == 404


def test_patch_and_other_office(lawyer_client, other_client, db_session):
    case = create_case(lawyer_client)
    opponent = add(lawyer_client, case["id"])
    url = f"/api/opponents/{opponent['id']}"
    response = lawyer_client.patch(url, json={"address": "نابلس"})
    assert response.status_code == 200
    assert response.json()["address"] == "نابلس" and response.json()["name"] == "سامي يوسف"
    assert lawyer_client.patch(url, json={"name": None}).status_code == 422
    assert other_client.patch(url, json={"name": "x"}).status_code == 404
    assert other_client.delete(url).status_code == 404

    update = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(opponent["id"]), AuditLog.action == AuditAction.update))
    assert update.before == {"address": "رام الله"} and update.after == {"address": "نابلس"}


def test_soft_delete_keeps_the_row(lawyer_client, db_session):
    case = create_case(lawyer_client)
    opponent = add(lawyer_client, case["id"])
    assert lawyer_client.delete(f"/api/opponents/{opponent['id']}").status_code == 204
    assert lawyer_client.get(f"/api/cases/{case['id']}/opponents").json() == []
    assert lawyer_client.delete(f"/api/opponents/{opponent['id']}").status_code == 404
    row = db_session.get(CaseOpponent, uuid.UUID(opponent["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None


def test_deleted_case_hides_its_opponents(lawyer_client):
    case = create_case(lawyer_client)
    opponent = add(lawyer_client, case["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/cases/{case['id']}/opponents").status_code == 404
    assert lawyer_client.post(f"/api/cases/{case['id']}/opponents", json=OPPONENT).status_code == 404
    assert lawyer_client.patch(f"/api/opponents/{opponent['id']}", json={"name": "x"}).status_code == 404


def test_archived_case_keeps_opponents_usable(lawyer_client):
    case = create_case(lawyer_client)
    lawyer_client.post(f"/api/cases/{case['id']}/archive")
    add(lawyer_client, case["id"])
    assert len(lawyer_client.get(f"/api/cases/{case['id']}/opponents").json()) == 1


def test_opponents_on_case(lawyer_client):
    case = create_case(lawyer_client)
    empty_case = create_case(lawyer_client, internal_no="2026/002")
    first = add(lawyer_client, case["id"], name="A")
    second = add(lawyer_client, case["id"], name="B")
    assert lawyer_client.delete(f"/api/opponents/{second['id']}").status_code == 204

    expected = [{"id": first["id"], "name": "A"}]
    assert lawyer_client.get(f"/api/cases/{case['id']}").json()["opponents"] == expected
    listed = {c["id"]: c["opponents"] for c in lawyer_client.get("/api/cases").json()}
    assert listed == {case["id"]: expected, empty_case["id"]: []}
    assert lawyer_client.get(f"/api/cases/{empty_case['id']}").json()["opponents"] == []
