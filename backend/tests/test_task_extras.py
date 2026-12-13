import uuid
from datetime import timedelta

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from app.models.office import User
from tests.conftest import make_user
from tests.test_cases import create as create_case
from tests.test_execs import create as create_exec
from tests.test_office_files import create as create_office_file


def add_task(client, matter_id, **body):
    response = client.post(f"/api/matters/{matter_id}/tasks", json={"text": "مهمة", **body})
    assert response.status_code == 201, response.text
    return response.json()


def test_workload(lawyer_client, db_session, seed):
    lawyer, admin = str(seed["lawyer"].id), str(seed["admin"].id)
    late = (office_today() - timedelta(days=2)).isoformat()
    later = (office_today() + timedelta(days=5)).isoformat()
    case = create_case(lawyer_client)
    office_file = create_office_file(lawyer_client)
    add_task(lawyer_client, case["id"], assignee_id=lawyer, due_on=late)
    add_task(lawyer_client, case["id"], assignee_id=lawyer, due_on=later)
    add_task(lawyer_client, office_file["id"], assignee_id=lawyer)
    add_task(lawyer_client, office_file["id"], assignee_id=lawyer, status="done", due_on=late)
    add_task(lawyer_client, office_file["id"], assignee_id=admin, due_on=late)
    add_task(lawyer_client, office_file["id"])
    closed = create_office_file(lawyer_client, internal_no="M-2", status="closed")
    add_task(lawyer_client, closed["id"], assignee_id=lawyer, due_on=late)
    archived = create_case(lawyer_client, internal_no="Q-2")
    add_task(lawyer_client, archived["id"], assignee_id=lawyer)
    lawyer_client.post(f"/api/cases/{archived['id']}/archive")
    deleted = create_exec(lawyer_client)
    add_task(lawyer_client, deleted["id"], assignee_id=admin)
    lawyer_client.delete(f"/api/execs/{deleted['id']}")
    make_user(db_session, seed["office"], "inactive@example.com", "lawyer").is_active = False
    db_session.commit()
    rows = {r["name"]: r for r in lawyer_client.get("/api/tasks/workload").json()}
    assert set(rows) == {"admin", "lawyer"}
    assert (rows["lawyer"]["open_tasks"], rows["lawyer"]["overdue_tasks"]) == (3, 1)
    assert (rows["admin"]["open_tasks"], rows["admin"]["overdue_tasks"]) == (1, 1)
    assert rows["admin"]["role"] == "admin"


def test_workload_is_per_office(lawyer_client, other_client, seed):
    case = create_case(lawyer_client)
    add_task(lawyer_client, case["id"], assignee_id=str(seed["lawyer"].id))
    rows = other_client.get("/api/tasks/workload").json()
    assert [(r["name"], r["open_tasks"]) for r in rows] == [("other", 0)]


def test_done_as_procedure(lawyer_client, db_session):
    item = create_exec(lawyer_client)
    task = add_task(lawyer_client, item["id"], kind="request", text="طلب بيع الأموال المحجوزة",
                    due_on="2026-11-28")
    response = lawyer_client.post(f"/api/tasks/{task['id']}/done-as-procedure")
    assert response.status_code == 200
    body = response.json()
    today = office_today().isoformat()
    assert body["task"]["status"] == "done" and body["task"]["done_on"] == today
    assert body["procedure"]["text"] == task["text"] and body["procedure"]["done_on"] == today
    assert body["procedure"]["matter_id"] == item["id"]
    got = lawyer_client.get(f"/api/execs/{item['id']}").json()
    assert got["next_request"] is None and got["last_procedure"]["id"] == body["procedure"]["id"]
    assert lawyer_client.post(f"/api/tasks/{task['id']}/done-as-procedure").status_code == 409
    actions = {(a.table_name, a.action) for a in db_session.scalars(select(AuditLog).where(
        AuditLog.record_id.in_([uuid.UUID(task["id"]), uuid.UUID(body["procedure"]["id"])])))}
    assert actions == {("s_tasks", AuditAction.create), ("s_tasks", AuditAction.update),
                       ("s_proc", AuditAction.create)}


def test_done_as_procedure_other_office_and_unknown(lawyer_client, other_client):
    case = create_case(lawyer_client)
    task = add_task(lawyer_client, case["id"])
    assert other_client.post(f"/api/tasks/{task['id']}/done-as-procedure").status_code == 404
    assert lawyer_client.post(f"/api/tasks/{uuid.uuid4()}/done-as-procedure").status_code == 404
    assert lawyer_client.get(f"/api/tasks/{task['id']}").json()["status"] == "pending"
