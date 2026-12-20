from app.api.common import office_today
from tests.test_cases import create as create_case
from tests.test_clients import create as create_person
from tests.test_execs import create as create_exec
from tests.test_invoices import create as create_invoice
from tests.test_sessions import add as add_session
from tests.test_stages import add as add_stage


def log(client, **params):
    response = client.get("/api/audit", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def history(client, matter_id):
    response = client.get(f"/api/matters/{matter_id}/history", params={"limit": 200})
    assert response.status_code == 200, response.text
    return response.json()


def test_office_log_is_for_admins(anon, lawyer_client, admin_client):
    assert anon.get("/api/audit").status_code == 401
    assert lawyer_client.get("/api/audit").status_code == 403
    assert admin_client.get("/api/audit").status_code == 200


def test_rows_newest_first_with_names_and_changes(lawyer_client, admin_client, seed):
    person = create_person(lawyer_client)
    lawyer_client.patch(f"/api/clients/{person['id']}", json={"phone": "0599000000"})
    rows = log(admin_client, table="clients")
    assert [r["action"] for r in rows] == ["update", "create"]
    update = rows[0]
    assert update["user_id"] == str(seed["lawyer"].id) and update["user_name"] == "lawyer"
    assert update["table_label"] == "العملاء" and update["record_id"] == person["id"]
    assert update["before"] == {"phone": person["phone"]} and update["after"] == {"phone": "0599000000"}
    assert rows[1]["after"]["name"] == person["name"]


def test_filters(lawyer_client, admin_client, seed):
    person = create_person(lawyer_client)
    case = create_case(lawyer_client)
    admin_client.post("/api/clients", json={"type": "individual", "name": "عميل المدير"})
    lawyer_id, admin_id = str(seed["lawyer"].id), str(seed["admin"].id)
    assert {r["user_id"] for r in log(admin_client, user_id=lawyer_id)} == {lawyer_id}
    assert {r["action"] for r in log(admin_client, action="login_success")} == {"login_success"}
    assert {r["user_id"] for r in log(admin_client, action="login_success")} == {lawyer_id, admin_id}
    assert [r["record_id"] for r in log(admin_client, record_id=person["id"])] == [person["id"]]
    assert {r["table_name"] for r in log(admin_client, record_id=case["id"])} == {"matters", "cases"}
    today = office_today().isoformat()
    assert log(admin_client, **{"from": today, "to": today})
    assert log(admin_client, **{"from": "2020-01-01", "to": "2020-12-31"}) == []
    assert admin_client.get("/api/audit?table=passwords").status_code == 422
    assert admin_client.get("/api/audit?from=2026-12-02&to=2026-12-01").status_code == 422
    assert admin_client.get("/api/audit?action=hack").status_code == 422
    assert len(log(admin_client, limit=2)) == 2


def test_file_history_collects_the_whole_file(lawyer_client):
    person = create_person(lawyer_client)
    case = create_case(lawyer_client, client_id=person["id"])
    task = lawyer_client.post(f"/api/matters/{case['id']}/tasks", json={"text": "مذكرة"}).json()
    lawyer_client.delete(f"/api/tasks/{task['id']}")
    stage = add_stage(lawyer_client, case["id"])
    session = add_session(lawyer_client, stage["id"])
    invoice = create_invoice(lawyer_client, case["id"])
    other = create_case(lawyer_client, internal_no="Q-2")
    lawyer_client.post(f"/api/matters/{other['id']}/tasks", json={"text": "ملف آخر"})

    rows = history(lawyer_client, case["id"])
    records = {r["record_id"] for r in rows}
    assert {case["id"], task["id"], stage["id"], session["id"], invoice["id"],
            invoice["lines"][0]["id"]} <= records
    assert other["id"] not in records and person["id"] not in records
    assert {r["table_name"] for r in rows} >= {"matters", "cases", "s_clients", "s_tasks", "stages", "sessions",
                                               "invoices", "inv_lines"}
    task_actions = [r["action"] for r in rows if r["record_id"] == task["id"]]
    assert task_actions == ["delete", "create"]
    assert rows[0]["table_name"] == "inv_lines"
    assert [r["table_name"] for r in rows[-2:]] == ["cases", "matters"]


def test_enforcement_file_history(lawyer_client):
    person = create_person(lawyer_client)
    item = create_exec(lawyer_client, client_id=person["id"], debtor_name="المدين")
    payment = lawyer_client.post(f"/api/execs/{item['id']}/payments", json={"amount": 100}).json()
    handover = lawyer_client.post(f"/api/execs/{item['id']}/disbursements", json={"amount": 50}).json()
    tables = {r["table_name"] for r in history(lawyer_client, item["id"])}
    assert tables >= {"matters", "execs", "exec_debtors", "exec_pay", "exec_disbursements", "s_clients"}
    records = {r["record_id"] for r in history(lawyer_client, item["id"])}
    assert {payment["id"], handover["id"]} <= records


def test_offices_are_kept_apart(lawyer_client, other_client, admin_client):
    case = create_case(lawyer_client)
    assert other_client.get(f"/api/matters/{case['id']}/history").status_code == 404
    other_rows = log(other_client)
    assert other_rows and all(r["record_id"] != case["id"] for r in other_rows)
    assert all(r["user_name"] in ("other", None) for r in other_rows)
    assert case["id"] in {r["record_id"] for r in log(admin_client)}
