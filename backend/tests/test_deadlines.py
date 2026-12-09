import uuid
from datetime import timedelta

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from app.models.case import Deadline
from tests.test_cases import create as create_case
from tests.test_judgments import add as add_judgment
from tests.test_stages import add as add_stage

DEADLINE = {"kind": "appeal", "affected_party": "الموكل", "trigger_event": "تبليغ الحكم",
            "starts_on": "2026-08-01", "duration_days": 30, "legal_basis": "قانون أصول المحاكمات"}


def day(offset: int) -> str:
    return (office_today() + timedelta(days=offset)).isoformat()


def add(client, matter_id, **overrides):
    response = client.post(f"/api/matters/{matter_id}/deadlines", json={**DEADLINE, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_deadlines_need_login(anon, lawyer_client):
    case = create_case(lawyer_client)
    assert anon.get(f"/api/matters/{case['id']}/deadlines").status_code == 401
    assert anon.post(f"/api/matters/{case['id']}/deadlines", json=DEADLINE).status_code == 401
    assert anon.get("/api/deadlines").status_code == 401


def test_create_calculates_the_date(lawyer_client, db_session):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"], calculated_on="2030-01-01", status="verified",
                   approved_on="2030-01-01")
    assert deadline["calculated_on"] == "2026-08-31"
    assert deadline["due_on"] == "2026-08-31"
    assert deadline["status"] == "calculated"
    assert deadline["approved_on"] is None and deadline["verified_by_id"] is None
    assert deadline["matter_id"] == case["id"]
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(deadline["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "deadlines"


def test_no_date_without_both_inputs(lawyer_client):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"], starts_on=None)
    assert deadline["calculated_on"] is None and deadline["due_on"] is None


def test_create_validation(lawyer_client):
    case = create_case(lawyer_client)
    url = f"/api/matters/{case['id']}/deadlines"
    assert lawyer_client.post(url, json={}).status_code == 422
    assert lawyer_client.post(url, json={**DEADLINE, "kind": "whenever"}).status_code == 422
    assert lawyer_client.post(url, json={**DEADLINE, "duration_days": 0}).status_code == 422
    assert lawyer_client.post(url, json={**DEADLINE, "duration_days": -5}).status_code == 422
    assert lawyer_client.post(url, json={**DEADLINE, "duration_days": 3651}).status_code == 422


def test_judgment_must_belong_to_this_case(lawyer_client, other_client):
    case = create_case(lawyer_client)
    other_case = create_case(lawyer_client, internal_no="2026/002")
    judgment = add_judgment(lawyer_client, add_stage(lawyer_client, case["id"])["id"])
    elsewhere = add_judgment(lawyer_client, add_stage(lawyer_client, other_case["id"])["id"])
    foreign_case = create_case(other_client)
    foreign = add_judgment(other_client, add_stage(other_client, foreign_case["id"])["id"])
    url = f"/api/matters/{case['id']}/deadlines"

    assert add(lawyer_client, case["id"], judgment_id=judgment["id"])["judgment_id"] == judgment["id"]
    assert lawyer_client.post(url, json={**DEADLINE, "judgment_id": elsewhere["id"]}).status_code == 422
    assert lawyer_client.post(url, json={**DEADLINE, "judgment_id": foreign["id"]}).status_code == 422
    lawyer_client.delete(f"/api/judgments/{judgment['id']}")
    assert lawyer_client.post(url, json={**DEADLINE, "judgment_id": judgment["id"]}).status_code == 422


def test_verify_with_same_date(lawyer_client, seed):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"])
    response = lawyer_client.post(f"/api/deadlines/{deadline['id']}/verify",
                                  json={"approved_on": "2026-08-31", "verified_by_id": str(seed["admin"].id)})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "verified"
    assert body["approved_on"] == "2026-08-31"
    assert body["verified_by_id"] == str(seed["lawyer"].id)


def test_verify_with_different_date_needs_reason(lawyer_client):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"])
    url = f"/api/deadlines/{deadline['id']}/verify"
    assert lawyer_client.post(url, json={"approved_on": "2026-09-02"}).status_code == 422
    assert lawyer_client.post(url, json={"approved_on": "2026-09-02", "change_reason": " "}).status_code == 422
    response = lawyer_client.post(url, json={"approved_on": "2026-09-02", "change_reason": "عطلة رسمية"})
    assert response.status_code == 200
    assert response.json()["due_on"] == "2026-09-02"
    assert response.json()["change_reason"] == "عطلة رسمية"
    assert lawyer_client.post(url, json={}).status_code == 422


def test_closed_deadline_cannot_be_verified(lawyer_client):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"])
    closed = lawyer_client.patch(f"/api/deadlines/{deadline['id']}", json={"status": "closed"})
    assert closed.status_code == 200 and closed.json()["status"] == "closed"
    assert lawyer_client.post(f"/api/deadlines/{deadline['id']}/verify",
                              json={"approved_on": "2026-08-31"}).status_code == 422


def test_status_can_only_be_set_to_closed(lawyer_client):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"])
    url = f"/api/deadlines/{deadline['id']}"
    assert lawyer_client.patch(url, json={"status": "verified"}).status_code == 422
    assert lawyer_client.patch(url, json={"status": None}).status_code == 422
    assert lawyer_client.patch(url, json={"approved_on": "2030-01-01"}).json()["approved_on"] is None


def test_changing_inputs_cancels_verification(lawyer_client, db_session):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"])
    url = f"/api/deadlines/{deadline['id']}"
    lawyer_client.post(f"{url}/verify", json={"approved_on": "2026-09-02", "change_reason": "عطلة"})

    kept = lawyer_client.patch(url, json={"legal_basis": "المادة 205"}).json()
    assert kept["status"] == "verified" and kept["approved_on"] == "2026-09-02"

    reset = lawyer_client.patch(url, json={"duration_days": 15}).json()
    assert reset["calculated_on"] == "2026-08-16"
    assert reset["status"] == "calculated"
    assert reset["approved_on"] is None and reset["verified_by_id"] is None and reset["change_reason"] is None
    assert reset["due_on"] == "2026-08-16"

    update = db_session.scalars(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(deadline["id"]), AuditLog.action == AuditAction.update)).all()[-1]
    assert update.after["status"] == "calculated"


def test_matter_list_order(lawyer_client):
    case = create_case(lawyer_client)
    undated = add(lawyer_client, case["id"], starts_on=None)
    later = add(lawyer_client, case["id"], starts_on="2026-09-01")
    sooner = add(lawyer_client, case["id"], starts_on="2026-07-01")
    ids = [d["id"] for d in lawyer_client.get(f"/api/matters/{case['id']}/deadlines").json()]
    assert ids == [sooner["id"], later["id"], undated["id"]]


def test_office_list_when(lawyer_client):
    case = create_case(lawyer_client)
    old = add(lawyer_client, case["id"], starts_on=day(-40))
    older = add(lawyer_client, case["id"], starts_on=day(-60))
    soon = add(lawyer_client, case["id"], starts_on=day(-25))
    later = add(lawyer_client, case["id"], starts_on=day(0))
    closed = add(lawyer_client, case["id"], starts_on=day(-20))
    lawyer_client.patch(f"/api/deadlines/{closed['id']}", json={"status": "closed"})
    undated = add(lawyer_client, case["id"], starts_on=None)

    ids = lambda q: [d["id"] for d in lawyer_client.get(f"/api/deadlines{q}").json()]
    assert ids("") == [soon["id"], later["id"]]
    assert ids("?when=past") == [old["id"], older["id"]]
    assert ids("?when=all") == [older["id"], old["id"], soon["id"], closed["id"], later["id"], undated["id"]]
    assert ids("?when=all&status=closed") == [closed["id"]]
    assert lawyer_client.get("/api/deadlines?when=later").status_code == 422

    row = lawyer_client.get("/api/deadlines").json()[0]
    assert row["matter_title"] == "نزاع ميراث" and row["internal_no"] == "2026/001"


def test_office_list_hides_deleted_cases_and_other_offices(lawyer_client, other_client):
    gone = create_case(lawyer_client)
    add(lawyer_client, gone["id"], starts_on=day(0))
    lawyer_client.delete(f"/api/cases/{gone['id']}")
    foreign = create_case(other_client)
    add(other_client, foreign["id"], starts_on=day(0))
    assert lawyer_client.get("/api/deadlines?when=all").json() == []


def test_other_office_gets_404(lawyer_client, other_client):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"])
    url = f"/api/deadlines/{deadline['id']}"
    assert other_client.get(f"/api/matters/{case['id']}/deadlines").status_code == 404
    assert other_client.post(f"/api/matters/{case['id']}/deadlines", json=DEADLINE).status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"legal_basis": "x"}).status_code == 404
    assert other_client.post(f"{url}/verify", json={"approved_on": "2026-08-31"}).status_code == 404
    assert other_client.delete(url).status_code == 404


def test_soft_delete_and_deleted_case(lawyer_client, db_session):
    case = create_case(lawyer_client)
    deadline = add(lawyer_client, case["id"])
    kept = add(lawyer_client, case["id"])
    assert lawyer_client.delete(f"/api/deadlines/{deadline['id']}").status_code == 204
    assert lawyer_client.get(f"/api/deadlines/{deadline['id']}").status_code == 404
    row = db_session.get(Deadline, uuid.UUID(deadline["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None

    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/deadlines/{kept['id']}").status_code == 404
    assert lawyer_client.get(f"/api/matters/{case['id']}/deadlines").status_code == 404
