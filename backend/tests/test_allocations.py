import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.matter import Matter
from app.models.finance import PaymentAllocation, Receipt
from tests.test_clients import create as create_person
from tests.test_fee_installments import add as add_installment, fees_invoice
from tests.test_invoices import create as create_invoice, file_with_client, money
from tests.test_receipts import issued_invoice, receive


def allocate(client, receipt_id, **body):
    return client.post(f"/api/receipts/{receipt_id}/allocations", json=body)


def test_allocate_to_a_line(lawyer_client, db_session):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    receipt = receive(lawyer_client, person["id"], amount="700")
    response = allocate(lawyer_client, receipt["id"], invoice_line_id=invoice["lines"][0]["id"])
    assert response.status_code == 201
    body = response.json()
    assert money(body["allocated"]) == Decimal("700") and money(body["unallocated"]) == 0
    line = body["allocations"][0]
    assert line["invoice_id"] == invoice["id"] and line["invoice_number"] == invoice["number"]
    assert line["matter_id"] == case["id"] and line["description"] == invoice["lines"][0]["description"]
    got = lawyer_client.get(f"/api/invoices/{invoice['id']}").json()
    assert money(got["lines"][0]["paid"]) == Decimal("700") and got["payment_status"] == "partial"
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(line["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "payment_allocations"


def test_whole_invoice_spreads_over_lines_in_order(lawyer_client):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    receipt = receive(lawyer_client, person["id"], amount="2000",
                      allocations=[{"invoice_id": invoice["id"], "amount": "1200"}])
    assert [money(a["amount"]) for a in receipt["allocations"]] == [Decimal("1000"), Decimal("200")]
    assert money(receipt["unallocated"]) == Decimal("800")
    rest = allocate(lawyer_client, receipt["id"], invoice_id=invoice["id"]).json()
    assert money(rest["allocations"][-1]["amount"]) == Decimal("300")
    assert money(rest["unallocated"]) == Decimal("500")
    assert lawyer_client.get(f"/api/invoices/{invoice['id']}").json()["payment_status"] == "paid"
    assert allocate(lawyer_client, receipt["id"], invoice_id=invoice["id"]).status_code == 409


def test_limits(lawyer_client):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    receipt = receive(lawyer_client, person["id"], amount="1200")
    line = invoice["lines"][0]["id"]
    assert allocate(lawyer_client, receipt["id"], invoice_line_id=line, amount="1000.01").status_code == 422
    assert allocate(lawyer_client, receipt["id"], invoice_id=invoice["id"], amount="1300").status_code == 422
    assert allocate(lawyer_client, receipt["id"], invoice_line_id=line, amount="1000").status_code == 201
    assert allocate(lawyer_client, receipt["id"], invoice_line_id=line).status_code == 409
    assert allocate(lawyer_client, receipt["id"], invoice_id=invoice["id"], amount="300").status_code == 422
    assert allocate(lawyer_client, receipt["id"], invoice_id=invoice["id"]).status_code == 201
    assert allocate(lawyer_client, receipt["id"], invoice_id=invoice["id"]).status_code == 409


def test_invoice_target_rules(lawyer_client, other_client, db_session):
    case, person = file_with_client(lawyer_client)
    other_case, _ = file_with_client(lawyer_client, internal_no="Q-2", national_id="407777777")
    draft = create_invoice(lawyer_client, case["id"])
    cancelled = create_invoice(lawyer_client, case["id"])
    lawyer_client.post(f"/api/invoices/{cancelled['id']}/cancel")
    someone_elses = issued_invoice(lawyer_client, other_case["id"])
    foreign_case, _ = file_with_client(other_client)
    foreign = other_client.post(f"/api/invoices/{create_invoice(other_client, foreign_case['id'])['id']}/issue").json()
    receipt = receive(lawyer_client, person["id"])
    for target in (draft, cancelled, someone_elses, foreign):
        assert allocate(lawyer_client, receipt["id"], invoice_id=target["id"]).status_code == 422
        assert allocate(lawyer_client, receipt["id"], invoice_line_id=target["lines"][0]["id"]).status_code == 422
    assert allocate(lawyer_client, receipt["id"], invoice_id=str(uuid.uuid4())).status_code == 422
    gone = issued_invoice(lawyer_client, case["id"])
    # The API refuses to delete a file with an issued invoice; data from before that rule may have one.
    db_session.get(Matter, uuid.UUID(case["id"])).deleted_at = datetime.now(timezone.utc)
    db_session.commit()
    assert allocate(lawyer_client, receipt["id"], invoice_id=gone["id"]).status_code == 422


def test_installment_targets(lawyer_client):
    case, person = file_with_client(lawyer_client)
    stranger = create_person(lawyer_client, name="عميل آخر", national_id="409999999")
    loose = add_installment(lawyer_client, case["id"], amount="800")
    invoice = fees_invoice(lawyer_client, case["id"])
    tied = add_installment(lawyer_client, case["id"], invoice_line_id=invoice["lines"][0]["id"])
    receipt = receive(lawyer_client, person["id"], amount="1000")
    assert allocate(lawyer_client, receipt["id"], fee_installment_id=tied["id"]).status_code == 422
    body = allocate(lawyer_client, receipt["id"], fee_installment_id=loose["id"]).json()
    assert money(body["allocations"][0]["amount"]) == Decimal("800")
    assert body["allocations"][0]["description"] == "قسط أتعاب" and body["allocations"][0]["matter_id"] == case["id"]
    got = lawyer_client.get(f"/api/fee-installments/{loose['id']}").json()
    assert got["payment_status"] == "paid"
    assert lawyer_client.delete(f"/api/fee-installments/{loose['id']}").status_code == 409
    others = receive(lawyer_client, stranger["id"], amount="10")
    other_loose = add_installment(lawyer_client, case["id"], amount="10")
    assert allocate(lawyer_client, others["id"], fee_installment_id=other_loose["id"]).status_code == 422
    allocate(lawyer_client, receipt["id"], invoice_line_id=invoice["lines"][0]["id"], amount="200")
    assert money(lawyer_client.get(f"/api/fee-installments/{tied['id']}").json()["paid"]) == Decimal("200")


def test_release_allocation(lawyer_client, db_session):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    receipt = receive(lawyer_client, person["id"], allocations=[{"invoice_id": invoice["id"]}])
    assert lawyer_client.post(f"/api/invoices/{invoice['id']}/cancel").status_code == 409
    first = receipt["allocations"][0]["id"]
    released = lawyer_client.delete(f"/api/allocations/{first}")
    assert released.status_code == 200 and money(released.json()["unallocated"]) == Decimal("1000")
    assert lawyer_client.get(f"/api/invoices/{invoice['id']}").json()["payment_status"] == "partial"
    assert lawyer_client.delete(f"/api/allocations/{first}").status_code == 404
    audit = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(first), AuditLog.action == AuditAction.delete))
    assert audit is not None


def test_failed_allocation_creates_nothing(lawyer_client, db_session):
    case, person = file_with_client(lawyer_client)
    draft = create_invoice(lawyer_client, case["id"])
    response = lawyer_client.post("/api/receipts", json={"client_id": person["id"], "amount": 100,
                                                          "allocations": [{"invoice_id": draft["id"]}]})
    assert response.status_code == 422
    assert db_session.scalar(select(Receipt.id)) is None
    assert db_session.scalar(select(PaymentAllocation.id)) is None


def test_other_office_cannot_release(lawyer_client, other_client):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    receipt = receive(lawyer_client, person["id"], allocations=[{"invoice_id": invoice["id"]}])
    assert other_client.delete(f"/api/allocations/{receipt['allocations'][0]['id']}").status_code == 404
