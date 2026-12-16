import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.case import CourtSession
from app.models.office import User
from tests.test_cases import create as create_case
from tests.test_stages import add as add_stage


def at(days: int, hour: int = 9) -> str:
    moment = datetime.now(timezone.utc).replace(hour=hour, minute=0, second=0, microsecond=0)
    return (moment + timedelta(days=days)).isoformat()


def add(client, stage_id, **overrides):
    body = {"scheduled_at": at(7), **overrides}
    response = client.post(f"/api/stages/{stage_id}/sessions", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def case_with_stage(client, **case_overrides):
    case = create_case(client, **case_overrides)
    return case, add_stage(client, case["id"])


def test_sessions_need_login(anon, lawyer_client):
    _, stage = case_with_stage(lawyer_client)
    assert anon.get(f"/api/stages/{stage['id']}/sessions").status_code == 401
    assert anon.post(f"/api/stages/{stage['id']}/sessions", json={"scheduled_at": at(1)}).status_code == 401
    assert anon.get("/api/sessions").status_code == 401


def test_create_and_get(lawyer_client, db_session, seed):
    _, stage = case_with_stage(lawyer_client)
    session = add(lawyer_client, stage["id"], scheduled_at="2027-01-10T10:00:00+02:00",
                  attending_lawyer_id=str(seed["lawyer"].id), notes="سماع الشهود")
    assert session["status"] == "scheduled"
    assert session["stage_id"] == stage["id"]
    assert datetime.fromisoformat(session["scheduled_at"]) == datetime(2027, 1, 10, 8, 0, tzinfo=timezone.utc)
    assert lawyer_client.get(f"/api/sessions/{session['id']}").json()["notes"] == "سماع الشهود"
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(session["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "sessions"


def test_create_validation(lawyer_client):
    _, stage = case_with_stage(lawyer_client)
    url = f"/api/stages/{stage['id']}/sessions"
    assert lawyer_client.post(url, json={}).status_code == 422
    assert lawyer_client.post(url, json={"scheduled_at": "2027-01-10T10:00:00"}).status_code == 422
    assert lawyer_client.post(url, json={"scheduled_at": at(1), "status": "maybe"}).status_code == 422


def test_past_dates_are_allowed(lawyer_client):
    _, stage = case_with_stage(lawyer_client)
    assert add(lawyer_client, stage["id"], scheduled_at=at(-30), status="held")["status"] == "held"


def test_lawyer_rules(lawyer_client, other_client, db_session, seed):
    _, stage = case_with_stage(lawyer_client)
    url = f"/api/stages/{stage['id']}/sessions"
    lawyer, admin = str(seed["lawyer"].id), str(seed["admin"].id)
    base = {"scheduled_at": at(3)}

    assert lawyer_client.post(url, json={**base, "attending_lawyer_id": str(seed["other_admin"].id)}).status_code == 422
    assert lawyer_client.post(url, json={**base, "attending_lawyer_id": str(uuid.uuid4())}).status_code == 422
    assert lawyer_client.post(url, json={**base, "substituting_for_id": admin}).status_code == 422
    assert lawyer_client.post(url, json={**base, "attending_lawyer_id": lawyer,
                                         "substituting_for_id": lawyer}).status_code == 422
    proxy = add(lawyer_client, stage["id"], attending_lawyer_id=lawyer, substituting_for_id=admin)
    assert proxy["substituting_for_id"] == admin

    user = db_session.get(User, seed["admin"].id)
    user.is_active = False
    db_session.commit()
    assert lawyer_client.post(url, json={**base, "attending_lawyer_id": admin}).status_code == 422
    edited = lawyer_client.patch(f"/api/sessions/{proxy['id']}", json={"notes": "ملاحظة"})
    assert edited.status_code == 200
    assert lawyer_client.patch(f"/api/sessions/{proxy['id']}", json={"attending_lawyer_id": None}).status_code == 422


def test_previous_session_rules(lawyer_client):
    case, stage = case_with_stage(lawyer_client)
    other_stage = add_stage(lawyer_client, case["id"], level="appeal")
    first = add(lawyer_client, stage["id"], scheduled_at=at(-7), status="postponed",
                postponement_reason="عدم التبليغ")
    elsewhere = add(lawyer_client, other_stage["id"])
    url = f"/api/stages/{stage['id']}/sessions"

    second = add(lawyer_client, stage["id"], previous_session_id=first["id"])
    assert second["previous_session_id"] == first["id"]
    assert lawyer_client.post(url, json={"scheduled_at": at(9), "previous_session_id": elsewhere["id"]}).status_code == 422
    assert lawyer_client.patch(f"/api/sessions/{first['id']}",
                               json={"previous_session_id": first["id"]}).status_code == 422
    lawyer_client.delete(f"/api/sessions/{first['id']}")
    assert lawyer_client.post(url, json={"scheduled_at": at(9), "previous_session_id": first["id"]}).status_code == 422


def test_patch(lawyer_client, db_session):
    _, stage = case_with_stage(lawyer_client)
    session = add(lawyer_client, stage["id"])
    url = f"/api/sessions/{session['id']}"
    response = lawyer_client.patch(url, json={"status": "postponed", "postponement_reason": "إضراب"})
    assert response.status_code == 200 and response.json()["status"] == "postponed"
    assert lawyer_client.patch(url, json={"scheduled_at": None}).status_code == 422
    assert lawyer_client.patch(url, json={"scheduled_at": "2027-01-10T10:00:00"}).status_code == 422
    update = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(session["id"]), AuditLog.action == AuditAction.update))
    assert update.after == {"status": "postponed", "postponement_reason": "إضراب"}


def test_other_office_gets_404(lawyer_client, other_client):
    case, stage = case_with_stage(lawyer_client)
    session = add(lawyer_client, stage["id"])
    url = f"/api/sessions/{session['id']}"
    assert other_client.get(f"/api/stages/{stage['id']}/sessions").status_code == 404
    assert other_client.post(f"/api/stages/{stage['id']}/sessions", json={"scheduled_at": at(1)}).status_code == 404
    assert other_client.get(f"/api/cases/{case['id']}/sessions").status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"notes": "x"}).status_code == 404
    assert other_client.delete(url).status_code == 404


def test_soft_delete_and_deleted_parents(lawyer_client, db_session):
    case, stage = case_with_stage(lawyer_client)
    session = add(lawyer_client, stage["id"])
    assert lawyer_client.delete(f"/api/sessions/{session['id']}").status_code == 204
    assert lawyer_client.get(f"/api/sessions/{session['id']}").status_code == 404
    row = db_session.get(CourtSession, uuid.UUID(session["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None

    kept = add(lawyer_client, stage["id"])
    lawyer_client.delete(f"/api/stages/{stage['id']}")
    assert lawyer_client.get(f"/api/sessions/{kept['id']}").status_code == 404
    assert lawyer_client.get(f"/api/stages/{stage['id']}/sessions").status_code == 404
    assert lawyer_client.get(f"/api/cases/{case['id']}/sessions").json() == []


def test_case_sessions_across_stages(lawyer_client):
    case, first_stage = case_with_stage(lawyer_client)
    appeal = add_stage(lawyer_client, case["id"], level="appeal", court="court_of_appeal", case_no="87/2026")
    old = add(lawyer_client, first_stage["id"], scheduled_at=at(-20))
    new = add(lawyer_client, appeal["id"], scheduled_at=at(5))
    rows = lawyer_client.get(f"/api/cases/{case['id']}/sessions").json()
    assert [r["id"] for r in rows] == [new["id"], old["id"]]
    assert rows[0]["case_no"] == "87/2026" and rows[0]["stage_level"] == "appeal"


def test_calendar_when(lawyer_client):
    _, stage = case_with_stage(lawyer_client)
    past_far = add(lawyer_client, stage["id"], scheduled_at=at(-10))
    past_near = add(lawyer_client, stage["id"], scheduled_at=at(-1))
    soon = add(lawyer_client, stage["id"], scheduled_at=at(1))
    later = add(lawyer_client, stage["id"], scheduled_at=at(40))
    ids = lambda q: [r["id"] for r in lawyer_client.get(f"/api/sessions{q}").json()]
    assert ids("") == [soon["id"], later["id"]]
    assert ids("?when=past") == [past_near["id"], past_far["id"]]
    assert ids("?when=all") == [past_far["id"], past_near["id"], soon["id"], later["id"]]
    assert lawyer_client.get("/api/sessions?when=someday").status_code == 422


def test_calendar_range_and_filters(lawyer_client, seed):
    _, stage = case_with_stage(lawyer_client)
    mine = add(lawyer_client, stage["id"], scheduled_at=at(2), attending_lawyer_id=str(seed["lawyer"].id))
    add(lawyer_client, stage["id"], scheduled_at=at(3), status="cancelled")
    add(lawyer_client, stage["id"], scheduled_at=at(20))

    week = {"from": at(0, 0), "to": at(7, 0)}
    rows = lawyer_client.get("/api/sessions", params=week).json()
    assert len(rows) == 2
    assert [r["id"] for r in lawyer_client.get(
        "/api/sessions", params={**week, "status": "scheduled"}).json()] == [mine["id"]]
    assert [r["id"] for r in lawyer_client.get(
        "/api/sessions", params={"attending_lawyer_id": str(seed["lawyer"].id)}).json()] == [mine["id"]]

    assert lawyer_client.get("/api/sessions", params={"from": at(7), "to": at(1)}).status_code == 422
    assert lawyer_client.get("/api/sessions", params={"from": "2027-01-01T00:00:00"}).status_code == 422
    assert lawyer_client.get("/api/sessions?limit=201").status_code == 422


def test_calendar_rows_carry_case_info(lawyer_client):
    case = create_case(lawyer_client)
    stage = add_stage(lawyer_client, case["id"])
    add(lawyer_client, stage["id"])
    [row] = lawyer_client.get("/api/sessions").json()
    assert row["case_id"] == case["id"]
    assert row["case_title"] == "نزاع ميراث"
    assert row["internal_no"] == "2026/001"
    assert row["stage_level"] == "first_instance"
    assert row["court"] == "nablus_first_instance"
    assert row["case_no"] == "55/2026"


def test_calendar_hides_deleted_cases_and_other_offices(lawyer_client, other_client):
    gone, gone_stage = case_with_stage(lawyer_client)
    add(lawyer_client, gone_stage["id"])
    lawyer_client.delete(f"/api/cases/{gone['id']}")
    _, foreign_stage = case_with_stage(other_client)
    add(other_client, foreign_stage["id"])
    assert lawyer_client.get("/api/sessions?when=all").json() == []


def test_next_session_on_case(lawyer_client):
    case, stage = case_with_stage(lawyer_client)
    url = f"/api/cases/{case['id']}"
    assert lawyer_client.get(url).json()["next_session"] is None

    add(lawyer_client, stage["id"], scheduled_at=at(-3))
    add(lawyer_client, stage["id"], scheduled_at=at(2), status="held")
    later = add(lawyer_client, stage["id"], scheduled_at=at(10))
    soon = add(lawyer_client, stage["id"], scheduled_at=at(4))
    nxt = lawyer_client.get(url).json()["next_session"]
    assert nxt["id"] == soon["id"]
    assert nxt["stage_id"] == stage["id"] and nxt["court"] == "nablus_first_instance"

    lawyer_client.patch(f"/api/sessions/{soon['id']}", json={"status": "postponed"})
    assert lawyer_client.get(url).json()["next_session"]["id"] == later["id"]
    lawyer_client.delete(f"/api/sessions/{later['id']}")
    assert lawyer_client.get(url).json()["next_session"] is None


def test_next_session_in_case_list(lawyer_client):
    case, stage = case_with_stage(lawyer_client)
    create_case(lawyer_client, internal_no="2026/002")
    session = add(lawyer_client, stage["id"])
    by_id = {c["id"]: c["next_session"] for c in lawyer_client.get("/api/cases").json()}
    assert by_id[case["id"]]["id"] == session["id"]
    assert list(by_id.values()).count(None) == 1
