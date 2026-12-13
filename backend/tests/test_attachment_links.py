import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from tests.test_attachments import add as add_attachment
from tests.test_cases import create as create_case
from tests.test_expenses import EXPENSE
from tests.test_judgments import JUDGMENT
from tests.test_sessions import at
from tests.test_stages import add as add_stage

TASK = {"text": "إعداد المذكرة الختامية"}
REQUIRED = {"text": "شهادة تسجيل الشركة"}


def file_attachment(client, matter_id):
    return add_attachment(client, f"/api/matters/{matter_id}/attachments")["id"]


def setup(client):
    case = create_case(client)
    other_case = create_case(client, internal_no="Q-2")
    return {
        "case": case,
        "own": file_attachment(client, case["id"]),
        "foreign_file": file_attachment(client, other_case["id"]),
        "general": add_attachment(client)["id"],
    }


def check_slot(client, create_url, body, field, own, wrong_ids):
    for wrong in [*wrong_ids, str(uuid.uuid4())]:
        assert client.post(create_url, json={**body, field: wrong}).status_code == 422, wrong
    created = client.post(create_url, json={**body, field: own})
    assert created.status_code == 201, created.text
    assert created.json()[field] == own
    return created.json()


def test_task_and_required_attachments(lawyer_client):
    s = setup(lawyer_client)
    wrong = [s["foreign_file"], s["general"]]
    task = check_slot(lawyer_client, f"/api/matters/{s['case']['id']}/tasks", TASK, "attachment_id", s["own"], wrong)
    url = f"/api/tasks/{task['id']}"
    assert lawyer_client.patch(url, json={"attachment_id": s["foreign_file"]}).status_code == 422
    assert lawyer_client.patch(url, json={"attachment_id": None}).json()["attachment_id"] is None
    item = check_slot(lawyer_client, f"/api/matters/{s['case']['id']}/required", REQUIRED,
                      "attachment_id", s["own"], wrong)
    assert lawyer_client.patch(f"/api/required/{item['id']}",
                               json={"attachment_id": s["general"]}).status_code == 422


def test_session_minutes_and_judgment_copy(lawyer_client):
    s = setup(lawyer_client)
    stage = add_stage(lawyer_client, s["case"]["id"])
    wrong = [s["foreign_file"], s["general"]]
    session = check_slot(lawyer_client, f"/api/stages/{stage['id']}/sessions", {"scheduled_at": at(3)},
                         "minutes_attachment_id", s["own"], wrong)
    assert lawyer_client.patch(f"/api/sessions/{session['id']}",
                               json={"minutes_attachment_id": s["general"]}).status_code == 422
    assert lawyer_client.patch(f"/api/sessions/{session['id']}", json={"notes": "x"}).status_code == 200
    judgment = check_slot(lawyer_client, f"/api/stages/{stage['id']}/judgments", JUDGMENT,
                          "copy_attachment_id", s["own"], wrong)
    assert lawyer_client.patch(f"/api/judgments/{judgment['id']}",
                               json={"copy_attachment_id": s["foreign_file"]}).status_code == 422


def test_expense_voucher(lawyer_client, other_client):
    s = setup(lawyer_client)
    foreign_office = add_attachment(other_client)["id"]
    office = check_slot(lawyer_client, "/api/expenses", EXPENSE, "voucher_attachment_id", s["general"],
                        [s["own"], foreign_office])
    on_file = check_slot(lawyer_client, f"/api/matters/{s['case']['id']}/expenses", EXPENSE,
                         "voucher_attachment_id", s["own"], [s["general"], s["foreign_file"]])
    assert lawyer_client.patch(f"/api/expenses/{office['id']}",
                               json={"voucher_attachment_id": s["own"]}).status_code == 422
    assert lawyer_client.patch(f"/api/expenses/{on_file['id']}",
                               json={"voucher_attachment_id": None}).status_code == 200


def test_deleted_attachment_cannot_be_linked(lawyer_client):
    s = setup(lawyer_client)
    lawyer_client.delete(f"/api/attachments/{s['own']}")
    response = lawyer_client.post(f"/api/matters/{s['case']['id']}/tasks", json={**TASK, "attachment_id": s["own"]})
    assert response.status_code == 422


def test_deleting_an_attachment_empties_its_slots(lawyer_client, db_session):
    s = setup(lawyer_client)
    case_id = s["case"]["id"]
    stage = add_stage(lawyer_client, case_id)
    task = lawyer_client.post(f"/api/matters/{case_id}/tasks", json={**TASK, "attachment_id": s["own"]}).json()
    session = lawyer_client.post(f"/api/stages/{stage['id']}/sessions",
                                 json={"scheduled_at": at(3), "minutes_attachment_id": s["own"]}).json()
    expense = lawyer_client.post(f"/api/matters/{case_id}/expenses",
                                 json={**EXPENSE, "voucher_attachment_id": s["own"]}).json()
    assert lawyer_client.delete(f"/api/attachments/{s['own']}").status_code == 204
    assert lawyer_client.get(f"/api/tasks/{task['id']}").json()["attachment_id"] is None
    assert lawyer_client.get(f"/api/sessions/{session['id']}").json()["minutes_attachment_id"] is None
    assert lawyer_client.get(f"/api/expenses/{expense['id']}").json()["voucher_attachment_id"] is None
    update = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(task["id"]), AuditLog.action == AuditAction.update))
    assert update.before == {"attachment_id": s["own"]} and update.after == {"attachment_id": None}
