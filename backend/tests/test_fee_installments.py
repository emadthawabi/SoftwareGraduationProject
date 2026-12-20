import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from app.models.finance import FeeInstallment, PaymentAllocation, PaymentMethod, Receipt
from tests.test_cases import create as create_case
from tests.test_invoices import create as create_invoice, file_with_client, money, pay_line


def add(client, matter_id, **body):
    response = client.post(f"/api/matters/{matter_id}/fee-installments", json={"amount": "1000", **body})
    assert response.status_code == 201, response.text
    return response.json()


def pay_directly(db, seed, installment, client_id, amount):
    receipt = Receipt(office_id=seed["office"].id, client_id=uuid.UUID(client_id), amount=Decimal(amount),
                      received_on=office_today(), method=PaymentMethod.cash)
    db.add(receipt)
    db.flush()
    db.add(PaymentAllocation(office_id=seed["office"].id, receipt_id=receipt.id, amount=Decimal(amount),
                             fee_installment_id=uuid.UUID(installment["id"])))
    db.commit()


def fees_invoice(client, matter_id, amount="1000", issue=True):
    invoice = create_invoice(client, matter_id, lines=[{"description": "أتعاب", "kind": "fees", "amount": amount},
                                                       {"description": "رسوم", "kind": "court_fees", "amount": "50"}])
    if issue:
        invoice = client.post(f"/api/invoices/{invoice['id']}/issue").json()
    return invoice


def test_installments_need_login(anon, lawyer_client):
    case = create_case(lawyer_client)
    assert anon.get(f"/api/matters/{case['id']}/fee-installments").status_code == 401
    assert anon.post(f"/api/matters/{case['id']}/fee-installments", json={"amount": 1}).status_code == 401


def test_create_list_and_overdue(lawyer_client, db_session):
    case = create_case(lawyer_client)
    late = add(lawyer_client, case["id"], due_on=(office_today() - timedelta(days=1)).isoformat())
    undated = add(lawyer_client, case["id"], amount="500")
    later = add(lawyer_client, case["id"], due_on="2099-01-01")
    assert late["overdue"] is True and later["overdue"] is False and undated["overdue"] is False
    assert late["payment_status"] == "unpaid" and money(late["remaining"]) == Decimal("1000")
    ids = [i["id"] for i in lawyer_client.get(f"/api/matters/{case['id']}/fee-installments").json()]
    assert ids == [late["id"], later["id"], undated["id"]]
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(late["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "fee_inst"
    for bad in ({"amount": 0}, {"amount": "1.001"}, {"due_on": "x"}):
        assert lawyer_client.post(f"/api/matters/{case['id']}/fee-installments", json=bad).status_code == 422
    assert lawyer_client.post(f"/api/matters/{uuid.uuid4()}/fee-installments", json={"amount": 1}).status_code == 404


def test_paid_on_its_own(lawyer_client, db_session, seed):
    case, person = file_with_client(lawyer_client)
    item = add(lawyer_client, case["id"], due_on=(office_today() - timedelta(days=3)).isoformat())
    pay_directly(db_session, seed, item, person["id"], "400")
    got = lawyer_client.get(f"/api/fee-installments/{item['id']}").json()
    assert money(got["paid"]) == Decimal("400") and got["payment_status"] == "partial" and got["overdue"] is True
    url = f"/api/fee-installments/{item['id']}"
    assert lawyer_client.patch(url, json={"amount": "300"}).status_code == 409
    assert lawyer_client.delete(url).status_code == 409
    pay_directly(db_session, seed, item, person["id"], "600")
    got = lawyer_client.get(url).json()
    assert got["payment_status"] == "paid" and got["overdue"] is False


def test_tie_to_fees_line_counts_once(lawyer_client, db_session, seed):
    case, _ = file_with_client(lawyer_client)
    invoice = fees_invoice(lawyer_client, case["id"])
    fees_line, court_line = invoice["lines"][0]["id"], invoice["lines"][1]["id"]
    item = add(lawyer_client, case["id"], invoice_line_id=fees_line)
    assert item["invoice_id"] == invoice["id"] and item["invoice_number"] == invoice["number"]
    pay_line(db_session, seed, invoice, 0, "700")
    got = lawyer_client.get(f"/api/fee-installments/{item['id']}").json()
    assert money(got["paid"]) == Decimal("700") and got["payment_status"] == "partial"
    assert money(lawyer_client.get(f"/api/invoices/{invoice['id']}").json()["paid"]) == Decimal("700")
    url = f"/api/fee-installments/{item['id']}"
    assert lawyer_client.patch(url, json={"invoice_line_id": None}).status_code == 409
    assert lawyer_client.patch(url, json={"amount": "900"}).status_code == 409
    other = add(lawyer_client, case["id"])
    assert lawyer_client.patch(f"/api/fee-installments/{other['id']}",
                               json={"invoice_line_id": fees_line}).status_code == 409
    assert lawyer_client.patch(f"/api/fee-installments/{other['id']}",
                               json={"invoice_line_id": court_line}).status_code == 422


def test_tie_rules(lawyer_client, db_session, seed):
    case, person = file_with_client(lawyer_client)
    other_case, _ = file_with_client(lawyer_client, internal_no="Q-2", national_id="407777777")
    other_invoice = fees_invoice(lawyer_client, other_case["id"])
    wrong_amount = fees_invoice(lawyer_client, case["id"], amount="999")
    url = f"/api/matters/{case['id']}/fee-installments"
    for line_id in (other_invoice["lines"][0]["id"], wrong_amount["lines"][0]["id"], str(uuid.uuid4())):
        assert lawyer_client.post(url, json={"amount": "1000", "invoice_line_id": line_id}).status_code == 422
    cancelled = fees_invoice(lawyer_client, case["id"], issue=False)
    lawyer_client.post(f"/api/invoices/{cancelled['id']}/cancel")
    assert lawyer_client.post(url, json={"amount": "1000",
                                         "invoice_line_id": cancelled["lines"][0]["id"]}).status_code == 422
    paid_alone = add(lawyer_client, case["id"])
    pay_directly(db_session, seed, paid_alone, person["id"], "100")
    fresh = fees_invoice(lawyer_client, case["id"])
    assert lawyer_client.patch(f"/api/fee-installments/{paid_alone['id']}",
                               json={"invoice_line_id": fresh["lines"][0]["id"]}).status_code == 409
    draft = fees_invoice(lawyer_client, case["id"], issue=False)
    tied = add(lawyer_client, case["id"], invoice_line_id=draft["lines"][0]["id"])
    assert tied["invoice_line_id"] == draft["lines"][0]["id"]
    assert lawyer_client.patch(f"/api/invoice-lines/{draft['lines'][0]['id']}",
                               json={"amount": "1200"}).status_code == 409
    assert lawyer_client.patch(f"/api/invoice-lines/{draft['lines'][0]['id']}",
                               json={"description": "أتعاب القسط الأول"}).status_code == 200
    untied = lawyer_client.patch(f"/api/fee-installments/{tied['id']}", json={"invoice_line_id": None}).json()
    assert untied["invoice_line_id"] is None and untied["invoice_number"] is None
    retied = lawyer_client.patch(f"/api/fee-installments/{tied['id']}",
                                 json={"amount": "1050", "invoice_line_id": None})
    assert retied.status_code == 200 and money(retied.json()["amount"]) == Decimal("1050")


def test_cancelling_or_deleting_the_invoice_unties(lawyer_client, db_session):
    case, _ = file_with_client(lawyer_client)
    issued = fees_invoice(lawyer_client, case["id"])
    draft = fees_invoice(lawyer_client, case["id"], issue=False)
    one = add(lawyer_client, case["id"], invoice_line_id=issued["lines"][0]["id"])
    two = add(lawyer_client, case["id"], invoice_line_id=draft["lines"][0]["id"])
    lawyer_client.post(f"/api/invoices/{issued['id']}/cancel")
    lawyer_client.delete(f"/api/invoices/{draft['id']}")
    for item in (one, two):
        assert lawyer_client.get(f"/api/fee-installments/{item['id']}").json()["invoice_line_id"] is None


def test_delete_frees_the_line(lawyer_client, db_session):
    case, _ = file_with_client(lawyer_client)
    invoice = fees_invoice(lawyer_client, case["id"])
    line_id = invoice["lines"][0]["id"]
    item = add(lawyer_client, case["id"], invoice_line_id=line_id)
    assert lawyer_client.delete(f"/api/fee-installments/{item['id']}").status_code == 204
    assert lawyer_client.get(f"/api/fee-installments/{item['id']}").status_code == 404
    row = db_session.get(FeeInstallment, uuid.UUID(item["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None and row.invoice_line_id is None
    audit = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(item["id"]), AuditLog.action == AuditAction.delete))
    assert audit.before["invoice_line_id"] == line_id
    assert add(lawyer_client, case["id"], invoice_line_id=line_id)["invoice_line_id"] == line_id


def test_deleted_file_and_other_office(lawyer_client, other_client):
    case = create_case(lawyer_client)
    item = add(lawyer_client, case["id"])
    url = f"/api/fee-installments/{item['id']}"
    assert other_client.get(f"/api/matters/{case['id']}/fee-installments").status_code == 404
    assert other_client.post(f"/api/matters/{case['id']}/fee-installments", json={"amount": 1}).status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"amount": 1}).status_code == 404
    assert other_client.delete(url).status_code == 404
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(url).status_code == 404
