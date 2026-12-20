import uuid
from decimal import Decimal

from tests.test_clients import create as create_person
from tests.test_fee_installments import add as add_installment, fees_invoice
from tests.test_invoices import create as create_invoice, file_with_client, money
from tests.test_receipts import issued_invoice, receive


def as_money(body):
    return {k: (money(v) if v is not None else None) for k, v in body.items()}


def test_matter_finance(lawyer_client):
    case, person = file_with_client(lawyer_client, agreed_fee="5000")
    invoice = fees_invoice(lawyer_client, case["id"])
    add_installment(lawyer_client, case["id"], invoice_line_id=invoice["lines"][0]["id"])
    loose = add_installment(lawyer_client, case["id"], amount="2000")
    create_invoice(lawyer_client, case["id"])
    receive(lawyer_client, person["id"], amount="3000",
            allocations=[{"invoice_id": invoice["id"], "amount": "1050"},
                         {"fee_installment_id": loose["id"], "amount": "500"}])
    expenses = f"/api/matters/{case['id']}/expenses"
    lawyer_client.post(expenses, json={"description": "تصوير", "amount": 25})
    lawyer_client.post(expenses, json={"description": "رسوم تبليغ", "amount": 40, "kind": "paid_fee"})
    got = as_money(lawyer_client.get(f"/api/matters/{case['id']}/finance").json())
    assert got == {
        "agreed_fee": Decimal("5000"), "fee_paid": Decimal("1500"),
        "installments_total": Decimal("3000"), "installments_paid": Decimal("1500"),
        "invoiced": Decimal("1050"), "invoice_paid": Decimal("1050"), "invoice_due": Decimal("0"),
        "expenses": Decimal("25"), "paid_fees": Decimal("40"),
    }


def test_client_finance(lawyer_client):
    case, person = file_with_client(lawyer_client, agreed_fee="5000")
    other_case, other = file_with_client(lawyer_client, internal_no="Q-2", national_id="407777777",
                                         agreed_fee="999")
    lawyer_client.post(f"/api/matters/{other_case['id']}/clients", json={"client_id": person["id"]})
    invoice = issued_invoice(lawyer_client, case["id"])
    issued_invoice(lawyer_client, other_case["id"])
    add_installment(lawyer_client, case["id"], amount="700")
    receive(lawyer_client, person["id"], amount="2000", allocations=[{"invoice_id": invoice["id"], "amount": "600"}])
    voided = receive(lawyer_client, person["id"], amount="400")
    lawyer_client.post(f"/api/receipts/{voided['id']}/void")
    got = as_money(lawyer_client.get(f"/api/clients/{person['id']}/finance").json())
    assert got == {
        "agreed_fees": Decimal("5999"), "invoiced": Decimal("1500"), "invoice_paid": Decimal("600"),
        "invoice_due": Decimal("900"), "installments_total": Decimal("700"), "installments_paid": Decimal("0"),
        "received": Decimal("2000"), "unallocated": Decimal("1400"),
    }
    assert money(lawyer_client.get(f"/api/clients/{other['id']}/finance").json()["invoiced"]) == Decimal("1500")


def test_summaries_are_per_office(lawyer_client, other_client):
    case, person = file_with_client(lawyer_client)
    assert other_client.get(f"/api/matters/{case['id']}/finance").status_code == 404
    assert other_client.get(f"/api/clients/{person['id']}/finance").status_code == 404
    assert lawyer_client.get(f"/api/matters/{uuid.uuid4()}/finance").status_code == 404
    lonely = create_person(lawyer_client, name="بلا ملفات", national_id="406666666")
    got = as_money(lawyer_client.get(f"/api/clients/{lonely['id']}/finance").json())
    assert all(v == 0 for v in got.values())
