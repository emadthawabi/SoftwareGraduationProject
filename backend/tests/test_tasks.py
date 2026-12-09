import uuid
from datetime import timedelta

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from app.models.office import User
from app.models.shared import Task
from tests.test_cases import create as create_case

TASK = {"text": "إعداد المذكرة الختامية", "due_on": "2026-11-23"}


def day(offset: int) -> str:
    return (office_today() + timedelta(days=offset)).isoformat()


def add(client, matter_id, **overrides):
    response = client.post(f"/api/matters/{matter_id}/tasks", json={**TASK, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_tasks_need_login(anon, lawyer_client):
    case = create_case(lawyer_client)
    assert anon.get(f"/api/matters/{case['id']}/tasks").status_code == 401
    assert anon.post(f"/api/matters/{case['id']}/tasks", json=TASK).status_code == 401
    assert anon.get("/api/tasks").status_code == 401


def test_create_and_validation(lawyer_client, db_session, seed):
    case = create_case(lawyer_client)
    task = add(lawyer_client, case["id"], assignee_id=str(seed["lawyer"].id))
    assert task["kind"] == "work" and task["status"] == "pending" and task["done_on"] is None
    assert task["assignee_id"] == str(seed["lawyer"].id)
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(task["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "s_tasks"
    url = f"/api/matters/{case['id']}/tasks"
    assert lawyer_client.post(url, json={"due_on": "2026-11-23"}).status_code == 422
    assert lawyer_client.post(url, json={**TASK, "kind": "party"}).status_code == 422
    assert lawyer_client.post(url, json={**TASK, "status": "maybe"}).status_code == 422


def test_assignee_rules(lawyer_client, db_session, seed):
    case = create_case(lawyer_client)
    url = f"/api/matters/{case['id']}/tasks"
    assert lawyer_client.post(url, json={**TASK, "assignee_id": str(seed["other_admin"].id)}).status_code == 422
    assert lawyer_client.post(url, json={**TASK, "assignee_id": str(uuid.uuid4())}).status_code == 422
    task = add(lawyer_client, case["id"], assignee_id=str(seed["admin"].id))
    user = db_session.get(User, seed["admin"].id)
    user.is_active = False
    db_session.commit()
    assert lawyer_client.post(url, json={**TASK, "assignee_id": str(seed["admin"].id)}).status_code == 422
    assert lawyer_client.patch(f"/api/tasks/{task['id']}", json={"due_on": "2026-12-01"}).status_code == 200
    assert lawyer_client.patch(f"/api/tasks/{task['id']}",
                               json={"assignee_id": str(seed["other_admin"].id)}).status_code == 422


def test_list_order_and_kind_filter(lawyer_client):
    case = create_case(lawyer_client)
    done = add(lawyer_client, case["id"], due_on="2026-01-01", status="done")
    undated = add(lawyer_client, case["id"], due_on=None)
    later = add(lawyer_client, case["id"], due_on="2026-12-01")
    sooner = add(lawyer_client, case["id"], due_on="2026-11-01")
    request = add(lawyer_client, case["id"], kind="request", text="طلب بيع الأموال المحجوزة", due_on="2026-11-28")
    ids = [t["id"] for t in lawyer_client.get(f"/api/matters/{case['id']}/tasks").json()]
    assert ids == [sooner["id"], request["id"], later["id"], undated["id"], done["id"]]
    only = lawyer_client.get(f"/api/matters/{case['id']}/tasks?kind=request").json()
    assert [t["id"] for t in only] == [request["id"]]


def test_tick_fills_and_clears_the_date(lawyer_client):
    case = create_case(lawyer_client)
    task = add(lawyer_client, case["id"])
    url = f"/api/tasks/{task['id']}"
    assert lawyer_client.patch(url, json={"status": "done"}).json()["done_on"] == office_today().isoformat()
    assert lawyer_client.patch(url, json={"status": "pending"}).json()["done_on"] is None
    assert lawyer_client.patch(url, json={"status": "done", "done_on": "2026-11-20"}).json()["done_on"] == "2026-11-20"
    assert lawyer_client.patch(url, json={"text": None}).status_code == 422


def test_office_tasks_list(lawyer_client, other_client, seed):
    case = create_case(lawyer_client)
    gone = create_case(lawyer_client, internal_no="2026/002")
    late = add(lawyer_client, case["id"], due_on=day(-2), assignee_id=str(seed["lawyer"].id))
    add(lawyer_client, case["id"], due_on=day(-5), status="done")
    add(lawyer_client, case["id"], due_on=None)
    future = add(lawyer_client, case["id"], due_on=day(3), assignee_id=str(seed["admin"].id))
    add(lawyer_client, gone["id"], due_on=day(-1))
    lawyer_client.delete(f"/api/cases/{gone['id']}")
    foreign = create_case(other_client)
    add(other_client, foreign["id"], due_on=day(-1))

    ids = lambda q: [t["id"] for t in lawyer_client.get(f"/api/tasks{q}").json()]
    assert ids("?overdue=true") == [late["id"]]
    assert ids(f"?assignee_id={seed['admin'].id}") == [future["id"]]
    assert len(ids("")) == 4
    assert len(ids("?status=done")) == 1
    row = lawyer_client.get("/api/tasks?overdue=true").json()[0]
    assert row["matter_title"] == "نزاع ميراث" and row["internal_no"] == "2026/001" and row["matter_type"] == "case"


def test_other_office_deleted_file_and_soft_delete(lawyer_client, other_client, db_session):
    case = create_case(lawyer_client)
    task = add(lawyer_client, case["id"])
    url = f"/api/tasks/{task['id']}"
    assert other_client.get(f"/api/matters/{case['id']}/tasks").status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"status": "done"}).status_code == 404

    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    row = db_session.get(Task, uuid.UUID(task["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None

    kept = add(lawyer_client, case["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/tasks/{kept['id']}").status_code == 404
