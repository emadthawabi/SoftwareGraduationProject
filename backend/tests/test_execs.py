import uuid
from decimal import Decimal

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from tests.test_cases import create as create_case
from tests.test_clients import create as create_person

EXEC = {"internal_no": "T-001", "exec_no": "تنفيذ 88/2026", "value": "25000",
        "bond": "حكم قطعي في الدعوى 145/2026", "original_case_no": "145/2026"}


def create(client, **overrides):
    response = client.post("/api/execs", json={**EXEC, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def money(value) -> Decimal:
    return Decimal(str(value))


def test_execs_need_login(anon):
    assert anon.get("/api/execs").status_code == 401
    assert anon.get("/api/execs/summary").status_code == 401
    assert anon.post("/api/execs", json=EXEC).status_code == 401


def test_create_defaults(lawyer_client, db_session):
    item = create(lawyer_client)
    assert item["title"] == EXEC["exec_no"] and item["status"] == "open"
    assert item["department"] == "دائرة تنفيذ نابلس" and item["original_case_no"] == "145/2026"
    assert money(item["value"]) == Decimal("25000")
    assert money(item["collected"]) == 0 and money(item["handed_over"]) == 0
    assert money(item["not_handed_over"]) == 0 and money(item["remaining"]) == Decimal("25000")
    assert item["debtors"] == [] and item["next_request"] is None and item["last_procedure"] is None
    tables = set(db_session.scalars(select(AuditLog.table_name).where(
        AuditLog.record_id == uuid.UUID(item["id"]), AuditLog.action == AuditAction.create)))
    assert tables == {"matters", "execs"}


def test_create_with_client_lawyer_and_debtor(lawyer_client, seed):
    person = create_person(lawyer_client)
    item = create(lawyer_client, client_id=person["id"], lawyer_id=str(seed["lawyer"].id),
                  debtor_name="شركة الأفق للتجارة")
    assert item["title"] == f"{person['name']} ضد شركة الأفق للتجارة"
    assert item["principal_client"] == {"id": person["id"], "name": person["name"]}
    assert item["principal_lawyer"]["id"] == str(seed["lawyer"].id)
    assert [d["name"] for d in item["debtors"]] == ["شركة الأفق للتجارة"]
    named = create(lawyer_client, internal_no="T-002", title="ملف الريان", client_id=person["id"],
                   debtor_name="مصنع الريان")
    assert named["title"] == "ملف الريان"


def test_create_validation(lawyer_client, other_client):
    url = "/api/execs"
    for missing in ("internal_no", "exec_no"):
        body = {k: v for k, v in EXEC.items() if k != missing}
        assert lawyer_client.post(url, json=body).status_code == 422, missing
    for bad in ({"value": -1}, {"status": "ongoing"}, {"opened_on": "2026-05-01", "closed_on": "2026-04-01"},
                {"client_id": str(uuid.uuid4())}, {"lawyer_id": str(uuid.uuid4())}, {"debtor_name": ""}):
        assert lawyer_client.post(url, json={**EXEC, **bad}).status_code == 422, bad
    create(lawyer_client)
    assert lawyer_client.post(url, json=EXEC).status_code == 409
    case = create_case(lawyer_client, internal_no="C-1")
    assert lawyer_client.post(url, json={**EXEC, "internal_no": "C-1"}).status_code == 409
    foreign = create_case(other_client, internal_no="O-1")
    for case_id in (foreign["id"], str(uuid.uuid4())):
        assert lawyer_client.post(url, json={**EXEC, "internal_no": "T-9", "original_case_id": case_id}).status_code == 422
    linked = create(lawyer_client, internal_no="T-3", original_case_id=case["id"])
    assert linked["original_case_id"] == case["id"]
    no_value = create(lawyer_client, internal_no="T-4", value=None)
    assert no_value["value"] is None and no_value["remaining"] is None


def test_next_request_and_last_procedure(lawyer_client):
    item = create(lawyer_client)
    tasks = f"/api/matters/{item['id']}/tasks"
    lawyer_client.post(tasks, json={"text": "عمل عادي", "due_on": "2026-01-01"})
    lawyer_client.post(tasks, json={"text": "طلب لاحق", "kind": "request", "due_on": "2026-12-30"})
    soon = lawyer_client.post(tasks, json={"text": "طلب بيع الأموال المحجوزة", "kind": "request",
                                           "due_on": "2026-11-28"}).json()
    lawyer_client.post(tasks, json={"text": "طلب منجز", "kind": "request", "due_on": "2026-01-01", "status": "done"})
    procedures = f"/api/matters/{item['id']}/procedures"
    lawyer_client.post(procedures, json={"text": "حجز الأموال", "done_on": "2026-10-01"})
    latest = lawyer_client.post(procedures, json={"text": "تبليغ إخطار", "done_on": "2026-10-20"}).json()
    got = lawyer_client.get(f"/api/execs/{item['id']}").json()
    assert got["next_request"] == {"id": soon["id"], "text": soon["text"], "due_on": "2026-11-28"}
    assert got["last_procedure"] == {"id": latest["id"], "text": "تبليغ إخطار", "done_on": "2026-10-20"}


def test_list_filters_and_search(lawyer_client, seed):
    person = create_person(lawyer_client)
    first = create(lawyer_client, client_id=person["id"], debtor_name="شركة الأفق")
    second = create(lawyer_client, internal_no="T-2", exec_no="تنفيذ 31/2026", status="closed",
                    department="دائرة تنفيذ رام الله", lawyer_id=str(seed["lawyer"].id))
    archived = create(lawyer_client, internal_no="T-3")
    lawyer_client.post(f"/api/execs/{archived['id']}/archive")
    ids = lambda query="": [x["id"] for x in lawyer_client.get(f"/api/execs{query}").json()]
    assert set(ids()) == {first["id"], second["id"]}
    assert ids("?archived=true") == [archived["id"]]
    assert ids("?status=closed") == [second["id"]]
    assert ids(f"?lawyer_id={seed['lawyer'].id}") == [second["id"]]
    assert ids(f"?client_id={person['id']}") == [first["id"]]
    assert ids("?q=الأفق") == [first["id"]]
    assert ids(f"?q={person['name']}") == [first["id"]]
    assert ids("?q=31/2026") == [second["id"]]
    assert ids("?q=رام الله") == [second["id"]]
    assert ids("?q=145/2026") and ids("?q=%") == []


def test_update(lawyer_client, db_session):
    item = create(lawyer_client)
    url = f"/api/execs/{item['id']}"
    changed = lawyer_client.patch(url, json={"value": "30000", "department": "دائرة تنفيذ جنين"})
    assert changed.status_code == 200
    assert money(changed.json()["remaining"]) == Decimal("30000")
    update = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(item["id"]), AuditLog.action == AuditAction.update,
        AuditLog.table_name == "execs"))
    assert update.after == {"value": "30000.00", "department": "دائرة تنفيذ جنين"}
    for field in ("title", "internal_no", "status", "exec_no"):
        assert lawyer_client.patch(url, json={field: None}).status_code == 422, field
    assert lawyer_client.patch(url, json={"original_case_id": str(uuid.uuid4())}).status_code == 422
    create(lawyer_client, internal_no="T-2")
    assert lawyer_client.patch(url, json={"internal_no": "T-2"}).status_code == 409
    assert lawyer_client.patch(url, json={"value": None}).json()["remaining"] is None


def test_archive_delete_and_type_separation(lawyer_client):
    item = create(lawyer_client)
    case = create_case(lawyer_client)
    url = f"/api/execs/{item['id']}"
    assert lawyer_client.get(f"/api/cases/{item['id']}").status_code == 404
    assert lawyer_client.get(f"/api/execs/{case['id']}").status_code == 404
    archived = lawyer_client.post(f"{url}/archive").json()["archived_at"]
    assert archived is not None
    assert lawyer_client.post(f"{url}/archive").json()["archived_at"] == archived
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    assert lawyer_client.get(f"/api/matters/{item['id']}/tasks").status_code == 404


def test_summary(lawyer_client):
    person = create_person(lawyer_client)
    first = create(lawyer_client, client_id=person["id"])
    create(lawyer_client, internal_no="T-2", value="12000")
    create(lawyer_client, internal_no="T-3", value=None)
    gone = create(lawyer_client, internal_no="T-4", value="999")
    lawyer_client.post(f"/api/execs/{first['id']}/payments", json={"amount": 5000})
    lawyer_client.post(f"/api/execs/{first['id']}/disbursements", json={"amount": 3000})
    lawyer_client.post(f"/api/execs/{gone['id']}/payments", json={"amount": 999})
    lawyer_client.delete(f"/api/execs/{gone['id']}")
    summary = {k: money(v) for k, v in lawyer_client.get("/api/execs/summary").json().items()}
    assert summary == {"value_total": Decimal("37000"), "collected": Decimal("5000"),
                       "handed_over": Decimal("3000"), "not_handed_over": Decimal("2000")}


def test_other_office_gets_404(lawyer_client, other_client):
    item = create(lawyer_client)
    url = f"/api/execs/{item['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"value": 1}).status_code == 404
    assert other_client.delete(url).status_code == 404
    assert other_client.post(f"{url}/archive").status_code == 404
    assert other_client.get("/api/execs").json() == []
    assert all(money(v) == 0 for v in other_client.get("/api/execs/summary").json().values())
    assert other_client.post("/api/execs", json=EXEC).status_code == 201


def test_today_is_used_for_dates(lawyer_client):
    item = create(lawyer_client)
    payment = lawyer_client.post(f"/api/execs/{item['id']}/payments", json={"amount": 10}).json()
    assert payment["paid_on"] == office_today().isoformat()
