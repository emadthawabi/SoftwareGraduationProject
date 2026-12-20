import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from app.models.finance import FeeInstallment, PaymentAllocation, PaymentMethod, Receipt, ReceiptEntryStatus
from tests.test_cases import create as create_case
from tests.test_clients import create as create_person

LINES = [{"description": "أتعاب المحاماة - الدفعة الأولى", "kind": "fees", "amount": "1000"},
         {"description": "رسوم تسجيل الدعوى", "kind": "court_fees", "amount": "500"}]


def money(value) -> Decimal:
    return Decimal(str(value))


def file_with_client(client, **case_overrides):
    person = create_person(client, **({"national_id": case_overrides.pop("national_id")}
                                      if "national_id" in case_overrides else {}))
    case = create_case(client, client_id=person["id"], **case_overrides)
    return case, person


def create(client, matter_id, **overrides):
    response = client.post("/api/invoices", json={"matter_id": matter_id, "lines": LINES, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def pay_line(db, seed, invoice, line_index, amount, voided=False, office=None):
    """Writes a receipt and its allocation directly. A voided one has its allocation
    released too, as voiding through the API does (and as the database requires)."""
    office = office or seed["office"]
    receipt = Receipt(office_id=office.id, client_id=uuid.UUID(invoice["client_id"]), amount=Decimal(amount),
                      received_on=office_today(), method=PaymentMethod.cash,
                      entry_status=ReceiptEntryStatus.voided if voided else ReceiptEntryStatus.posted)
    db.add(receipt)
    db.flush()
    db.add(PaymentAllocation(office_id=office.id, receipt_id=receipt.id, amount=Decimal(amount),
                             invoice_line_id=uuid.UUID(invoice["lines"][line_index]["id"]),
                             deleted_at=datetime.now(timezone.utc) if voided else None))
    db.commit()


def test_invoices_need_login(anon):
    assert anon.get("/api/invoices").status_code == 401
    assert anon.get("/api/invoices/summary").status_code == 401
    assert anon.post("/api/invoices", json={"matter_id": str(uuid.uuid4())}).status_code == 401


def test_create_draft_with_lines(lawyer_client, db_session):
    case, person = file_with_client(lawyer_client)
    invoice = create(lawyer_client, case["id"], due_on="2027-01-31", notes="تُدفع خلال شهر")
    year = office_today().year
    assert invoice["number"] == f"{year}/0001" and invoice["status"] == "draft"
    assert invoice["client_id"] == person["id"] and invoice["client_name"] == person["name"]
    assert invoice["matter_title"] == case["title"] and invoice["issued_on"] is None
    assert [line["kind"] for line in invoice["lines"]] == ["fees", "court_fees"]
    assert money(invoice["total"]) == Decimal("1500") and money(invoice["paid"]) == 0
    assert money(invoice["remaining"]) == Decimal("1500") and invoice["payment_status"] == "unpaid"
    tables = [a.table_name for a in db_session.scalars(select(AuditLog).where(AuditLog.action == AuditAction.create))
              if a.table_name in ("invoices", "inv_lines")]
    assert sorted(tables) == ["inv_lines", "inv_lines", "invoices"]
    assert create(lawyer_client, case["id"])["number"] == f"{year}/0002"
    assert create(lawyer_client, case["id"], number="خاص-7")["number"] == "خاص-7"
    assert create(lawyer_client, case["id"])["number"] == f"{year}/0003"


def test_create_validation(lawyer_client, other_client):
    case, person = file_with_client(lawyer_client)
    url = "/api/invoices"
    stranger = create_person(lawyer_client, name="عميل آخر", national_id="409999999")
    foreign = create_case(other_client)
    bare = create_case(lawyer_client, internal_no="Q-2")
    assert lawyer_client.post(url, json={"matter_id": case["id"], "client_id": stranger["id"]}).status_code == 422
    assert lawyer_client.post(url, json={"matter_id": bare["id"]}).status_code == 422
    assert lawyer_client.post(url, json={"matter_id": foreign["id"]}).status_code == 404
    assert lawyer_client.post(url, json={"matter_id": str(uuid.uuid4())}).status_code == 404
    for bad in ({"description": "", "amount": 1}, {"description": "x", "amount": 0},
                {"description": "x", "amount": 1, "kind": "tips"}):
        assert lawyer_client.post(url, json={"matter_id": case["id"], "lines": [bad]}).status_code == 422, bad
    create(lawyer_client, case["id"], number="A-1")
    assert lawyer_client.post(url, json={"matter_id": case["id"], "number": "A-1"}).status_code == 409


def test_lines_only_change_while_draft(lawyer_client):
    case, _ = file_with_client(lawyer_client)
    invoice = create(lawyer_client, case["id"])
    added = lawyer_client.post(f"/api/invoices/{invoice['id']}/lines",
                               json={"description": "مصاريف تبليغ", "kind": "expenses", "amount": "40"})
    assert added.status_code == 201 and money(added.json()["total"]) == Decimal("1540")
    line_id = invoice["lines"][0]["id"]
    changed = lawyer_client.patch(f"/api/invoice-lines/{line_id}", json={"amount": "1200"})
    assert money(changed.json()["total"]) == Decimal("1740")
    assert lawyer_client.patch(f"/api/invoice-lines/{line_id}", json={"amount": None}).status_code == 422
    removed = lawyer_client.delete(f"/api/invoice-lines/{invoice['lines'][1]['id']}")
    assert removed.status_code == 200 and money(removed.json()["total"]) == Decimal("1240")
    lawyer_client.post(f"/api/invoices/{invoice['id']}/issue")
    assert lawyer_client.post(f"/api/invoices/{invoice['id']}/lines",
                              json={"description": "x", "amount": 1}).status_code == 409
    assert lawyer_client.patch(f"/api/invoice-lines/{line_id}", json={"amount": 1}).status_code == 409
    assert lawyer_client.delete(f"/api/invoice-lines/{line_id}").status_code == 409


def test_issue(lawyer_client):
    case, _ = file_with_client(lawyer_client)
    empty = create(lawyer_client, case["id"], lines=[])
    assert lawyer_client.post(f"/api/invoices/{empty['id']}/issue").status_code == 422
    invoice = create(lawyer_client, case["id"])
    issued = lawyer_client.post(f"/api/invoices/{invoice['id']}/issue").json()
    assert issued["status"] == "issued" and issued["issued_on"] == office_today().isoformat()
    assert lawyer_client.post(f"/api/invoices/{invoice['id']}/issue").status_code == 409
    dated = create(lawyer_client, case["id"])
    response = lawyer_client.post(f"/api/invoices/{dated['id']}/issue", json={"issued_on": "2026-11-30"})
    assert response.json()["issued_on"] == "2026-11-30"


def test_update_rules(lawyer_client):
    case, _ = file_with_client(lawyer_client)
    other_person = create_person(lawyer_client, name="شريك", national_id="408888888")
    lawyer_client.post(f"/api/matters/{case['id']}/clients", json={"client_id": other_person["id"]})
    invoice = create(lawyer_client, case["id"])
    url = f"/api/invoices/{invoice['id']}"
    assert lawyer_client.patch(url, json={"client_id": other_person["id"], "number": "N-1"}).status_code == 200
    assert lawyer_client.patch(url, json={"client_id": str(uuid.uuid4())}).status_code == 422
    assert lawyer_client.patch(url, json={"number": None}).status_code == 422
    create(lawyer_client, case["id"], number="N-2")
    assert lawyer_client.patch(url, json={"number": "N-2"}).status_code == 409
    lawyer_client.post(f"{url}/issue")
    assert lawyer_client.patch(url, json={"number": "N-3"}).status_code == 409
    assert lawyer_client.patch(url, json={"due_on": "2027-02-01", "notes": "تذكير"}).status_code == 200
    lawyer_client.post(f"{url}/cancel")
    assert lawyer_client.patch(url, json={"due_on": "2027-03-01"}).status_code == 409
    assert lawyer_client.patch(url, json={"notes": "أُلغيت بطلب الموكل"}).status_code == 200


def test_paid_amounts_are_calculated(lawyer_client, db_session, seed):
    case, _ = file_with_client(lawyer_client)
    invoice = lawyer_client.post(f"/api/invoices/{create(lawyer_client, case['id'])['id']}/issue").json()
    url = f"/api/invoices/{invoice['id']}"
    pay_line(db_session, seed, invoice, 0, "400")
    pay_line(db_session, seed, invoice, 1, "999", voided=True)
    got = lawyer_client.get(url).json()
    assert money(got["paid"]) == Decimal("400") and got["payment_status"] == "partial"
    assert money(got["lines"][0]["paid"]) == Decimal("400") and money(got["lines"][1]["paid"]) == 0
    assert lawyer_client.post(f"{url}/cancel").status_code == 409
    pay_line(db_session, seed, invoice, 0, "600")
    pay_line(db_session, seed, invoice, 1, "500")
    got = lawyer_client.get(url).json()
    assert got["payment_status"] == "paid" and money(got["remaining"]) == 0


def test_list_filters_and_summary(lawyer_client, db_session, seed):
    case, person = file_with_client(lawyer_client)
    other_case, other_person = file_with_client(lawyer_client, internal_no="Q-2", national_id="407777777")
    draft = create(lawyer_client, case["id"], number="D-1")
    unpaid = lawyer_client.post(f"/api/invoices/{create(lawyer_client, case['id'], number='U-1')['id']}/issue").json()
    partial = lawyer_client.post(f"/api/invoices/{create(lawyer_client, other_case['id'], number='P-1')['id']}/issue",
                                 json={"issued_on": "2026-10-01"}).json()
    paid = lawyer_client.post(f"/api/invoices/{create(lawyer_client, case['id'], number='F-1')['id']}/issue").json()
    cancelled = create(lawyer_client, case["id"], number="C-1")
    lawyer_client.post(f"/api/invoices/{cancelled['id']}/cancel")
    pay_line(db_session, seed, partial, 0, "100")
    pay_line(db_session, seed, paid, 0, "1000")
    pay_line(db_session, seed, paid, 1, "500")
    ids = lambda query="": {x["id"] for x in lawyer_client.get(f"/api/invoices{query}").json()}
    assert ids() == {draft["id"], unpaid["id"], partial["id"], paid["id"], cancelled["id"]}
    assert ids("?status=issued") == {unpaid["id"], partial["id"], paid["id"]}
    assert ids("?status=issued&payment_status=unpaid") == {unpaid["id"]}
    assert ids("?payment_status=partial") == {partial["id"]}
    assert ids("?payment_status=paid") == {paid["id"]}
    assert ids(f"?client_id={other_person['id']}") == {partial["id"]}
    assert ids(f"?matter_id={other_case['id']}") == {partial["id"]}
    assert ids("?from=2026-09-01&to=2026-10-31") == {partial["id"]}
    assert ids("?q=U-") == {unpaid["id"]}
    summary = {k: money(v) for k, v in lawyer_client.get("/api/invoices/summary").json().items()}
    assert summary == {"total": Decimal("4500"), "collected": Decimal("1600"), "due": Decimal("2900")}


def test_delete_only_drafts_and_untie_installments(lawyer_client, db_session, seed):
    case, _ = file_with_client(lawyer_client)
    draft = create(lawyer_client, case["id"])
    installment = FeeInstallment(office_id=seed["office"].id, matter_id=uuid.UUID(case["id"]), amount=Decimal("1000"),
                                 invoice_line_id=uuid.UUID(draft["lines"][0]["id"]))
    db_session.add(installment)
    db_session.commit()
    assert lawyer_client.delete(f"/api/invoices/{draft['id']}").status_code == 204
    assert lawyer_client.get(f"/api/invoices/{draft['id']}").status_code == 404
    db_session.refresh(installment)
    assert installment.invoice_line_id is None
    issued = create(lawyer_client, case["id"])
    lawyer_client.post(f"/api/invoices/{issued['id']}/issue")
    assert lawyer_client.delete(f"/api/invoices/{issued['id']}").status_code == 409
    year = office_today().year
    assert create(lawyer_client, case["id"])["number"] == f"{year}/0003"


def test_deleted_file_hides_invoices(lawyer_client):
    case, _ = file_with_client(lawyer_client)
    invoice = create(lawyer_client, case["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/invoices/{invoice['id']}").status_code == 404
    assert lawyer_client.get("/api/invoices").json() == []


def test_other_office_gets_404(lawyer_client, other_client):
    case, _ = file_with_client(lawyer_client)
    invoice = create(lawyer_client, case["id"])
    url = f"/api/invoices/{invoice['id']}"
    line = f"/api/invoice-lines/{invoice['lines'][0]['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"notes": "x"}).status_code == 404
    assert other_client.delete(url).status_code == 404
    assert other_client.post(f"{url}/issue").status_code == 404
    assert other_client.post(f"{url}/cancel").status_code == 404
    assert other_client.post(f"{url}/lines", json={"description": "x", "amount": 1}).status_code == 404
    assert other_client.patch(line, json={"amount": 1}).status_code == 404
    assert other_client.delete(line).status_code == 404
    assert other_client.get("/api/invoices").json() == []
    assert all(money(v) == 0 for v in other_client.get("/api/invoices/summary").json().values())
    other_case = create_case(other_client)
    assert other_client.post("/api/invoices", json={"matter_id": other_case["id"], "client_id": invoice["client_id"]}).status_code == 422
