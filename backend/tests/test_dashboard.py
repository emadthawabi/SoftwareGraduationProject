from datetime import timedelta
from decimal import Decimal

from app.api.common import office_today
from tests.test_cases import create as create_case
from tests.test_clients import create as create_person
from tests.test_deadlines import add as add_deadline
from tests.test_exec_payments import pay
from tests.test_execs import create as create_exec
from tests.test_fee_installments import add as add_installment
from tests.test_invoices import money
from tests.test_office_files import create as create_office_file
from tests.test_receipts import issued_invoice, receive
from tests.test_sessions import add as add_session, at
from tests.test_stages import add as add_stage


def day(offset: int) -> str:
    return (office_today() + timedelta(days=offset)).isoformat()


def task(client, matter_id, **body):
    response = client.post(f"/api/matters/{matter_id}/tasks", json={"text": "مهمة", **body})
    assert response.status_code == 201, response.text
    return response.json()


def test_dashboard_needs_login(anon):
    assert anon.get("/api/dashboard").status_code == 401


def test_cards_and_lists(lawyer_client):
    person = create_person(lawyer_client)
    case = create_case(lawyer_client, client_id=person["id"])
    create_case(lawyer_client, internal_no="Q-2")
    create_case(lawyer_client, internal_no="Q-3", status="closed")
    archived = create_case(lawyer_client, internal_no="Q-4")
    lawyer_client.post(f"/api/cases/{archived['id']}/archive")
    stage = add_stage(lawyer_client, case["id"])
    soon = add_session(lawyer_client, stage["id"], scheduled_at=at(2))
    add_session(lawyer_client, stage["id"], scheduled_at=at(10))
    add_session(lawyer_client, stage["id"], scheduled_at=at(3), status="cancelled")
    task(lawyer_client, case["id"], due_on=day(-1))
    closed = create_case(lawyer_client, internal_no="Q-5", status="closed")
    task(lawyer_client, closed["id"], due_on=day(-1))

    invoice = issued_invoice(lawyer_client, case["id"])
    receive(lawyer_client, person["id"], amount="500", allocations=[{"invoice_id": invoice["id"]}])
    item = create_exec(lawyer_client, internal_no="T-1", client_id=person["id"])
    pay(lawyer_client, item["id"], amount=1000)
    lawyer_client.post(f"/api/execs/{item['id']}/disbursements", json={"amount": 300})
    lawyer_client.post("/api/expenses", json={"description": "إيجار", "amount": 2500})

    board = lawyer_client.get("/api/dashboard").json()
    cards = board["cards"]
    assert cards["open_cases"] == 2 and cards["clients"] == 1
    assert cards["sessions_next_7_days"] == 1 and cards["nearest_session_at"].startswith(soon["scheduled_at"][:16])
    assert cards["overdue_tasks"] == 1
    assert money(cards["fees_due"]) == Decimal("1000") and money(cards["exec_not_handed_over"]) == Decimal("700")
    latest = {c["internal_no"] for c in board["latest_cases"]}
    assert len(latest) == 4 and "Q-4" not in latest
    assert [s["status"] for s in board["upcoming_sessions"]] == ["scheduled", "scheduled"]
    assert board["upcoming_sessions"][0]["id"] == soon["id"]
    m = {k: money(v) for k, v in board["money"].items()}
    assert m["invoiced"] == Decimal("1500") and m["collected"] == Decimal("500")
    assert m["expenses_this_month"] == Decimal("2500")


def test_attention_list(lawyer_client, seed):
    person = create_person(lawyer_client)
    case = create_case(lawyer_client, client_id=person["id"])
    late = task(lawyer_client, case["id"], text="مذكرة متأخرة", due_on=day(-2), assignee_id=str(seed["lawyer"].id))
    tomorrow = task(lawyer_client, case["id"], text="مراجعة الموكل", due_on=day(1))
    task(lawyer_client, case["id"], text="بعيدة", due_on=day(5))
    task(lawyer_client, case["id"], text="منجزة", due_on=day(0), status="done")
    task(lawyer_client, case["id"], text="بلا موعد")
    required = lawyer_client.post(f"/api/matters/{case['id']}/required",
                                  json={"text": "شهادة تسجيل", "due_on": day(2)}).json()
    deadline = add_deadline(lawyer_client, case["id"], starts_on=day(-25), duration_days=30)
    add_deadline(lawyer_client, case["id"], starts_on=day(-10), duration_days=30)
    installment = add_installment(lawyer_client, case["id"], amount="800", due_on=day(-3))
    receive(lawyer_client, person["id"], amount="300", allocations=[{"fee_installment_id": installment["id"]}])

    item = create_exec(lawyer_client, internal_no="T-1", client_id=person["id"])
    request = task(lawyer_client, item["id"], kind="request", text="طلب بيع", due_on=day(6))
    pay(lawyer_client, item["id"], amount=1000)
    office_file = create_office_file(lawyer_client)
    task(lawyer_client, office_file["id"], kind="upcoming_procedure", text="بعد عشرة أيام", due_on=day(10))
    closed = create_office_file(lawyer_client, internal_no="M-2", status="closed")
    task(lawyer_client, closed["id"], text="ملف مغلق", due_on=day(0))

    items = lawyer_client.get("/api/dashboard").json()["attention"]
    got = [(i["kind"], i["item_id"]) for i in items]
    assert got == [
        ("installment", installment["id"]), ("task", late["id"]), ("task", tomorrow["id"]),
        ("required", required["id"]), ("deadline", deadline["id"]), ("request", request["id"]),
        ("handover", item["id"]),
    ]
    by_kind = {i["kind"]: i for i in items}
    assert money(by_kind["installment"]["amount"]) == Decimal("500")
    assert money(by_kind["handover"]["amount"]) == Decimal("1000") and by_kind["handover"]["due_on"] is None
    assert items[1]["assignee_name"] == "lawyer" and items[1]["matter_title"] == case["title"]
    assert by_kind["request"]["matter_type"] == "enforcement"


def test_office_fees_uncollected(lawyer_client):
    person = create_person(lawyer_client)
    office_file = create_office_file(lawyer_client, client_id=person["id"], agreed_fee="3000")
    create_office_file(lawyer_client, internal_no="M-2", agreed_fee="500", client_id=person["id"])
    installment = add_installment(lawyer_client, office_file["id"], amount="1000")
    receive(lawyer_client, person["id"], amount="1000", allocations=[{"fee_installment_id": installment["id"]}])
    board = lawyer_client.get("/api/dashboard").json()
    assert money(board["money"]["office_fees_uncollected"]) == Decimal("2500")


def test_dashboard_is_per_office(lawyer_client, other_client):
    case = create_case(lawyer_client)
    task(lawyer_client, case["id"], due_on=day(-1))
    board = other_client.get("/api/dashboard").json()
    assert board["cards"]["open_cases"] == 0 and board["cards"]["overdue_tasks"] == 0
    assert board["attention"] == [] and board["latest_cases"] == [] and board["upcoming_sessions"] == []


def test_nav_counts_need_login(anon):
    assert anon.get("/api/nav-counts").status_code == 401


def test_nav_counts(lawyer_client):
    create_person(lawyer_client)
    create_person(lawyer_client, name="عميل ثان")
    case = create_case(lawyer_client)
    create_case(lawyer_client, internal_no="Q-2", status="closed")
    archived = create_case(lawyer_client, internal_no="Q-3")
    lawyer_client.post(f"/api/cases/{archived['id']}/archive")
    stage = add_stage(lawyer_client, case["id"])
    add_session(lawyer_client, stage["id"], scheduled_at=at(2))
    add_session(lawyer_client, stage["id"], scheduled_at=at(10))
    create_exec(lawyer_client, internal_no="T-1")
    create_exec(lawyer_client, internal_no="T-2", status="closed")
    create_office_file(lawyer_client)
    create_office_file(lawyer_client, internal_no="M-2", status="closed")

    assert lawyer_client.get("/api/nav-counts").json() == {
        "open_cases": 1, "sessions_next_7_days": 1, "open_execs": 1, "open_office_files": 1, "clients": 2}


def test_nav_counts_per_office(lawyer_client, other_client):
    create_person(lawyer_client)
    create_case(lawyer_client)
    create_exec(lawyer_client, internal_no="T-1")
    create_office_file(lawyer_client)
    assert set(other_client.get("/api/nav-counts").json().values()) == {0}
