import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from tests.test_cases import create as create_case
from tests.test_lists import add as add_category

EXPENSE = {"description": "إيجار المكتب لشهر تشرين الثاني", "amount": 2500}


def add(client, url="/api/expenses", **overrides):
    response = client.post(url, json={**EXPENSE, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def money(value) -> Decimal:
    return Decimal(str(value))


def test_expenses_need_login(anon):
    assert anon.get("/api/expenses").status_code == 401
    assert anon.get("/api/expenses/summary").status_code == 401
    assert anon.post("/api/expenses", json=EXPENSE).status_code == 401


def test_office_expense_defaults(admin_client, lawyer_client, db_session):
    rent = add_category(admin_client, "إيجار")
    expense = add(lawyer_client, category_id=rent["id"], amount="2500.5")
    assert expense["matter_id"] is None and expense["kind"] == "expense"
    assert expense["spent_on"] == office_today().isoformat()
    assert expense["category_name"] == "إيجار" and money(expense["amount"]) == Decimal("2500.50")
    assert expense["matter_title"] is None
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(expense["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "s_exp"
    assert audit.after["amount"] == "2500.50"


def test_validation(admin_client, other_client):
    url = "/api/expenses"
    contracts = add_category(admin_client, "عقود", kind="attachment_category")
    foreign = add_category(other_client, "إيجار")
    old = add_category(admin_client, "قديم")
    admin_client.delete(f"/api/lists/{old['id']}")
    for bad in ({"amount": 0}, {"amount": -5}, {"amount": "1.234"}, {"description": ""},
                {"kind": "bribe"}, {"spent_on": "2026-13-01"}):
        assert admin_client.post(url, json={**EXPENSE, **bad}).status_code == 422, bad
    assert admin_client.post(url, json={"amount": 5}).status_code == 422
    for category in (contracts["id"], foreign["id"], old["id"], str(uuid.uuid4())):
        assert admin_client.post(url, json={**EXPENSE, "category_id": category}).status_code == 422
    assert admin_client.post(url, json={**EXPENSE, "matter_id": str(uuid.uuid4())}).status_code == 404


def test_matter_expenses(lawyer_client):
    case = create_case(lawyer_client)
    url = f"/api/matters/{case['id']}/expenses"
    fee = add(lawyer_client, url, description="رسوم تبليغ المدعى عليهم", amount=40,
              kind="paid_fee", spent_on="2026-09-30")
    copies = add(lawyer_client, matter_id=case["id"], description="تصوير مستندات", amount=25,
                 spent_on="2026-10-14")
    assert fee["matter_id"] == case["id"] and fee["kind"] == "paid_fee"
    assert copies["matter_title"] == case["title"] and copies["internal_no"] == case["internal_no"]
    assert copies["matter_type"] == "case"
    assert [x["id"] for x in lawyer_client.get(url).json()] == [copies["id"], fee["id"]]
    assert lawyer_client.post(f"/api/matters/{uuid.uuid4()}/expenses", json=EXPENSE).status_code == 404


def test_list_filters(admin_client, lawyer_client):
    rent = add_category(admin_client, "إيجار")
    power = add_category(admin_client, "كهرباء وماء")
    case = create_case(lawyer_client)
    office_rent = add(lawyer_client, category_id=rent["id"], spent_on="2026-11-01")
    office_power = add(lawyer_client, category_id=power["id"], description="فاتورة الكهرباء",
                       amount=320, spent_on="2026-11-05")
    on_case = add(lawyer_client, matter_id=case["id"], description="أتعاب خبير مساحة", amount=600,
                  kind="paid_fee", spent_on="2026-10-20")
    ids = lambda query="": [x["id"] for x in lawyer_client.get(f"/api/expenses{query}").json()]
    assert ids() == [office_power["id"], office_rent["id"], on_case["id"]]
    assert ids("?scope=office") == [office_power["id"], office_rent["id"]]
    assert ids("?scope=matters") == [on_case["id"]]
    assert ids(f"?matter_id={case['id']}") == [on_case["id"]]
    assert ids(f"?category_id={rent['id']}") == [office_rent["id"]]
    assert ids("?kind=paid_fee") == [on_case["id"]]
    assert ids("?from=2026-11-01&to=2026-11-04") == [office_rent["id"]]
    assert ids("?q=الكهرباء") == [office_power["id"]]
    assert ids("?q=%") == []
    assert ids("?limit=1&offset=1") == [office_rent["id"]]
    assert lawyer_client.get("/api/expenses?scope=everything").status_code == 422


def test_summary(lawyer_client):
    today = office_today()
    last_month = today.replace(day=1) - timedelta(days=1)
    case = create_case(lawyer_client)
    gone = create_case(lawyer_client, internal_no="Q-2")
    add(lawyer_client, amount="100.25", spent_on=today.isoformat())
    add(lawyer_client, amount=50, spent_on=last_month.isoformat())
    add(lawyer_client, matter_id=case["id"], amount=30, spent_on=today.isoformat())
    add(lawyer_client, matter_id=case["id"], amount=7, spent_on=last_month.isoformat())
    deleted = add(lawyer_client, amount=1000)
    lawyer_client.delete(f"/api/expenses/{deleted['id']}")
    add(lawyer_client, matter_id=gone["id"], amount=999)
    lawyer_client.delete(f"/api/cases/{gone['id']}")
    summary = {k: money(v) for k, v in lawyer_client.get("/api/expenses/summary").json().items()}
    assert summary == {
        "office_total": Decimal("150.25"), "office_this_month": Decimal("100.25"),
        "matters_total": Decimal("37.00"), "matters_this_month": Decimal("30.00"),
        "this_month": Decimal("130.25"), "total": Decimal("187.25"),
    }
    assert len(lawyer_client.get("/api/expenses").json()) == 4


def test_update(admin_client, lawyer_client, db_session):
    rent = add_category(admin_client, "إيجار")
    other = add_category(admin_client, "أخرى")
    case = create_case(lawyer_client)
    expense = add(lawyer_client, category_id=rent["id"])
    url = f"/api/expenses/{expense['id']}"
    changed = lawyer_client.patch(url, json={"amount": "2600", "matter_id": case["id"]})
    assert changed.status_code == 200
    assert money(changed.json()["amount"]) == Decimal("2600") and changed.json()["matter_id"] is None
    updates = db_session.scalars(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(expense["id"]), AuditLog.action == AuditAction.update)).all()
    assert len(updates) == 1 and updates[0].after == {"amount": "2600.00"}
    assert lawyer_client.patch(url, json={"category_id": other["id"]}).json()["category_name"] == "أخرى"
    assert lawyer_client.patch(url, json={"category_id": None}).json()["category_name"] is None
    for field in ("description", "amount", "spent_on", "kind"):
        assert lawyer_client.patch(url, json={field: None}).status_code == 422, field
    assert lawyer_client.patch(url, json={"amount": 0}).status_code == 422
    assert lawyer_client.patch(url, json={"category_id": str(uuid.uuid4())}).status_code == 422


def test_deleted_category_keeps_its_name(admin_client, lawyer_client):
    old = add_category(admin_client, "ضيافة")
    expense = add(lawyer_client, category_id=old["id"])
    admin_client.delete(f"/api/lists/{old['id']}")
    url = f"/api/expenses/{expense['id']}"
    assert lawyer_client.get(url).json()["category_name"] == "ضيافة"
    edited = lawyer_client.patch(url, json={"description": "قهوة وضيافة", "category_id": old["id"]})
    assert edited.status_code == 200 and edited.json()["category_name"] == "ضيافة"


def test_delete(lawyer_client, db_session):
    expense = add(lawyer_client)
    url = f"/api/expenses/{expense['id']}"
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    assert lawyer_client.delete(url).status_code == 404
    audit = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(expense["id"]), AuditLog.action == AuditAction.delete))
    assert audit is not None


def test_expense_of_deleted_file_is_hidden(lawyer_client):
    case = create_case(lawyer_client)
    expense = add(lawyer_client, matter_id=case["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/expenses/{expense['id']}").status_code == 404
    assert lawyer_client.patch(f"/api/expenses/{expense['id']}", json={"amount": 1}).status_code == 404
    assert lawyer_client.get(f"/api/matters/{case['id']}/expenses").status_code == 404


def test_other_office_cannot_see_or_change(lawyer_client, other_client):
    case = create_case(lawyer_client)
    expense = add(lawyer_client, matter_id=case["id"])
    url = f"/api/expenses/{expense['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"amount": 1}).status_code == 404
    assert other_client.delete(url).status_code == 404
    assert other_client.get("/api/expenses").json() == []
    assert all(money(v) == 0 for v in other_client.get("/api/expenses/summary").json().values())
    assert other_client.get(f"/api/matters/{case['id']}/expenses").status_code == 404
    assert other_client.post("/api/expenses", json={**EXPENSE, "matter_id": case["id"]}).status_code == 404
