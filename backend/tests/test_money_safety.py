"""Money cannot be hidden by a deletion, and every change of money is checked after its lock.

SQLite ignores FOR UPDATE, so the races are forced: `first()` runs another request just when a
request asks for its lock, as if that other one committed while this one was waiting. The
request must then see the new state. Real locks are tested in test_money_locks.py (PostgreSQL).
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.api import invoices as invoices_api
from app.api import receipts as receipts_api
from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from app.models.client import Client
from app.models.shared import MatterClient
from app.services import money_locks
from tests.test_cases import create as create_case
from tests.test_clients import create as create_person
from tests.test_execs import create as create_exec
from tests.test_fee_installments import add as add_installment
from tests.test_invoices import create as create_invoice, file_with_client, money
from tests.test_office_files import create as create_office_file
from tests.test_receipts import issued_invoice, receive

FILE_MONEY = "This file has invoices or payments: archive it instead"
CLIENT_MONEY = "This client has invoices or receipts"
KINDS = {"cases": create_case, "execs": create_exec, "office-files": create_office_file}


def refused(response, detail):
    assert (response.status_code, response.json()) == (409, {"detail": detail})


def file_of(client, kind):
    person = create_person(client)
    return KINDS[kind](client, client_id=person["id"]), person


def pay(client, person, amount="100", **target):
    return receive(client, person["id"], amount=amount, allocations=[target])


def first(monkeypatch, module, name, action):
    """Runs `action` once, just before the next call of module.name."""
    original = getattr(module, name)

    def wrapper(*args, **kwargs):
        monkeypatch.setattr(module, name, original)
        action()
        return original(*args, **kwargs)

    monkeypatch.setattr(module, name, wrapper)


# ----- deleting a file -----

@pytest.mark.parametrize("kind", KINDS)
def test_file_with_an_issued_invoice_cannot_be_deleted(lawyer_client, kind):
    file, _ = file_of(lawyer_client, kind)
    invoice = issued_invoice(lawyer_client, file["id"])
    url = f"/api/{kind}/{file['id']}"
    before = lawyer_client.get("/api/invoices/summary").json()
    refused(lawyer_client.delete(url), FILE_MONEY)
    assert lawyer_client.get("/api/invoices/summary").json() == before
    assert lawyer_client.get(url).status_code == 200
    lawyer_client.post(f"/api/invoices/{invoice['id']}/cancel")
    assert lawyer_client.delete(url).status_code == 204


@pytest.mark.parametrize("kind", KINDS)
def test_file_with_a_paid_instalment_cannot_be_deleted(lawyer_client, kind):
    file, person = file_of(lawyer_client, kind)
    item = add_installment(lawyer_client, file["id"], amount="500")
    receipt = pay(lawyer_client, person, fee_installment_id=item["id"])
    url = f"/api/{kind}/{file['id']}"
    refused(lawyer_client.delete(url), FILE_MONEY)
    lawyer_client.post(f"/api/receipts/{receipt['id']}/void")
    assert lawyer_client.delete(url).status_code == 204


@pytest.mark.parametrize("kind", KINDS)
def test_drafts_unpaid_instalments_and_expenses_do_not_block(lawyer_client, kind):
    file, _ = file_of(lawyer_client, kind)
    create_invoice(lawyer_client, file["id"])
    add_installment(lawyer_client, file["id"], amount="500")
    lawyer_client.post(f"/api/matters/{file['id']}/expenses", json={"amount": "10", "description": "طوابع"})
    assert lawyer_client.delete(f"/api/{kind}/{file['id']}").status_code == 204


def test_enforcement_file_with_collected_money_cannot_be_deleted(lawyer_client):
    file, _ = file_of(lawyer_client, "execs")
    url = f"/api/execs/{file['id']}"
    payment = lawyer_client.post(f"{url}/payments", json={"amount": 5000}).json()
    handover = lawyer_client.post(f"{url}/disbursements", json={"amount": 100}).json()
    before = lawyer_client.get("/api/execs/summary").json()
    refused(lawyer_client.delete(url), FILE_MONEY)
    assert lawyer_client.get("/api/execs/summary").json() == before
    lawyer_client.delete(f"/api/exec-disbursements/{handover['id']}")
    refused(lawyer_client.delete(url), FILE_MONEY)
    lawyer_client.delete(f"/api/exec-payments/{payment['id']}")
    assert lawyer_client.delete(url).status_code == 204


# ----- unlinking and deleting a client -----

def test_client_with_an_invoice_cannot_be_unlinked(lawyer_client):
    case, person = file_with_client(lawyer_client)
    invoice = create_invoice(lawyer_client, case["id"])  # even a draft
    url = f"/api/matters/{case['id']}/clients/{person['id']}"
    refused(lawyer_client.delete(url), CLIENT_MONEY)
    lawyer_client.post(f"/api/invoices/{invoice['id']}/cancel")
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.delete(f"/api/clients/{person['id']}").status_code == 204


def test_client_with_a_handover_cannot_be_unlinked(lawyer_client):
    file, person = file_of(lawyer_client, "execs")
    base = f"/api/execs/{file['id']}"
    lawyer_client.post(f"{base}/payments", json={"amount": 100})
    handover = lawyer_client.post(f"{base}/disbursements", json={"amount": 100}).json()
    url = f"/api/matters/{file['id']}/clients/{person['id']}"
    refused(lawyer_client.delete(url), CLIENT_MONEY)
    lawyer_client.delete(f"/api/exec-disbursements/{handover['id']}")
    assert lawyer_client.delete(url).status_code == 204


def test_client_with_a_receipt_cannot_be_deleted(lawyer_client):
    person = create_person(lawyer_client)
    receipt = receive(lawyer_client, person["id"])
    refused(lawyer_client.delete(f"/api/clients/{person['id']}"), CLIENT_MONEY)
    lawyer_client.post(f"/api/receipts/{receipt['id']}/void")
    assert lawyer_client.delete(f"/api/clients/{person['id']}").status_code == 204


def test_client_with_an_invoice_but_no_link_cannot_be_deleted(lawyer_client, db_session):
    """Data from before the unlink rule."""
    case, person = file_with_client(lawyer_client)
    create_invoice(lawyer_client, case["id"])
    link = db_session.scalar(select(MatterClient).where(MatterClient.client_id == uuid.UUID(person["id"])))
    link.deleted_at = datetime.now(timezone.utc)
    db_session.commit()
    refused(lawyer_client.delete(f"/api/clients/{person['id']}"), CLIENT_MONEY)


def test_links_of_another_office_do_not_keep_a_client(lawyer_client, other_client, db_session, seed):
    """B-4: a wrong link planted by SQL."""
    case = create_case(lawyer_client)
    person = create_person(other_client)
    db_session.add(MatterClient(office_id=seed["office"].id, matter_id=uuid.UUID(case["id"]),
                                client_id=uuid.UUID(person["id"])))
    db_session.commit()
    assert other_client.delete(f"/api/clients/{person['id']}").status_code == 204
    assert db_session.get(Client, uuid.UUID(person["id"])).deleted_at is not None


# ----- the other request commits while this one waits for its lock -----

def test_delete_file_while_a_payment_arrives(lawyer_client, monkeypatch):
    file, _ = file_of(lawyer_client, "execs")
    first(monkeypatch, money_locks, "lock_matters",
          lambda: lawyer_client.post(f"/api/execs/{file['id']}/payments", json={"amount": 100}))
    refused(lawyer_client.delete(f"/api/execs/{file['id']}"), FILE_MONEY)


@pytest.mark.parametrize("path,body", [
    ("/api/invoices", {"lines": [{"description": "أتعاب", "kind": "fees", "amount": "1"}]}),
    ("/api/matters/{id}/fee-installments", {"amount": "1"}),
    ("/api/execs/{id}/payments", {"amount": "1"}),
    ("/api/execs/{id}/disbursements", {"amount": "1"}),
])
def test_no_money_on_a_file_deleted_meanwhile(lawyer_client, monkeypatch, path, body):
    file, _ = file_of(lawyer_client, "execs")
    body = {"matter_id": file["id"], **body} if path == "/api/invoices" else body
    first(monkeypatch, money_locks, "lock_matters",
          lambda: lawyer_client.delete(f"/api/execs/{file['id']}"))
    assert lawyer_client.post(path.format(id=file["id"]), json=body).status_code == 404


def test_cancel_while_a_payment_arrives(lawyer_client, monkeypatch):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    first(monkeypatch, money_locks, "lock_matters",
          lambda: pay(lawyer_client, person, invoice_id=invoice["id"]))
    response = lawyer_client.post(f"/api/invoices/{invoice['id']}/cancel")
    assert response.status_code == 409
    after = lawyer_client.get(f"/api/invoices/{invoice['id']}").json()
    assert (after["status"], money(after["paid"])) == ("issued", Decimal("100"))


def test_delete_draft_while_it_is_issued_and_paid(lawyer_client, monkeypatch):
    case, person = file_with_client(lawyer_client)
    invoice = create_invoice(lawyer_client, case["id"])

    def issue_and_pay():
        lawyer_client.post(f"/api/invoices/{invoice['id']}/issue")
        pay(lawyer_client, person, invoice_id=invoice["id"])

    first(monkeypatch, money_locks, "lock_matters", issue_and_pay)
    assert lawyer_client.delete(f"/api/invoices/{invoice['id']}").status_code == 409
    assert lawyer_client.get(f"/api/invoices/{invoice['id']}").status_code == 200


@pytest.mark.parametrize("method,path,body", [
    ("patch", "/api/invoice-lines/{line}", {"amount": "999"}),
    ("delete", "/api/invoice-lines/{line}", None),
    ("post", "/api/invoices/{id}/lines", {"description": "x", "kind": "fees", "amount": "9"}),
    ("post", "/api/invoices/{id}/issue", None),
])
def test_change_a_draft_while_it_is_issued(lawyer_client, monkeypatch, method, path, body):
    case, _ = file_with_client(lawyer_client)
    invoice = create_invoice(lawyer_client, case["id"])
    first(monkeypatch, money_locks, "lock_matters",
          lambda: lawyer_client.post(f"/api/invoices/{invoice['id']}/issue"))
    url = path.format(id=invoice["id"], line=invoice["lines"][0]["id"])
    response = lawyer_client.request(method, url, json=body)
    assert response.status_code == 409
    assert money(lawyer_client.get(f"/api/invoices/{invoice['id']}").json()["total"]) == Decimal("1500")


@pytest.mark.parametrize("method,body", [("delete", None), ("patch", {"amount": "50"})])
def test_change_an_instalment_while_it_is_paid(lawyer_client, monkeypatch, method, body):
    case, person = file_with_client(lawyer_client)
    item = add_installment(lawyer_client, case["id"], amount="100")
    first(monkeypatch, money_locks, "lock_matters",
          lambda: pay(lawyer_client, person, fee_installment_id=item["id"]))
    url = f"/api/fee-installments/{item['id']}"
    assert lawyer_client.request(method, url, json=body).status_code == 409
    after = lawyer_client.get(url).json()
    assert money(after["amount"]) == money(after["paid"]) == Decimal("100")


def test_allocation_released_twice(lawyer_client, monkeypatch, db_session):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    receipt = pay(lawyer_client, person, invoice_id=invoice["id"])
    url = f"/api/allocations/{receipt['allocations'][0]['id']}"
    other = []
    first(monkeypatch, receipts_api, "lock_receipt", lambda: other.append(lawyer_client.delete(url)))
    response = lawyer_client.delete(url)
    assert (other[0].status_code, response.status_code) == (200, 404)
    deletes = db_session.scalars(select(AuditLog).where(
        AuditLog.table_name == "payment_allocations", AuditLog.action == AuditAction.delete)).all()
    assert len(deletes) == 1


def test_payments_lock_files_client_and_targets_first(lawyer_client, monkeypatch):
    """The order that avoids deadlocks: files, client, then invoices and instalments."""
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    item = add_installment(lawyer_client, case["id"], amount="100")
    locked = []
    original = money_locks.lock_rows

    def record(db, auth, model, ids, allow_references=False):
        locked.append(model.__name__)
        original(db, auth, model, ids, allow_references)

    monkeypatch.setattr(money_locks, "lock_rows", record)
    receive(lawyer_client, person["id"], amount="200", allocations=[
        {"fee_installment_id": item["id"], "amount": "100"}, {"invoice_id": invoice["id"], "amount": "100"}])
    assert locked == ["Matter", "Client", "Invoice", "FeeInstallment"]


# ----- invoice numbers (C-08) -----

def test_a_very_long_number_does_not_break_automatic_numbers(lawyer_client):
    case, _ = file_with_client(lawyer_client)
    year = office_today().year
    create_invoice(lawyer_client, case["id"], number=f"{year}/" + "9" * 45)
    create_invoice(lawyer_client, case["id"], number=f"{year}/1234567")
    assert create_invoice(lawyer_client, case["id"])["number"] == f"{year}/0001"


def test_numbers_after_the_last_six_digit_one(lawyer_client):
    case, _ = file_with_client(lawyer_client)
    year = office_today().year
    create_invoice(lawyer_client, case["id"], number=f"{year}/999999")
    assert create_invoice(lawyer_client, case["id"])["number"] == f"{year}/1000000"
    assert create_invoice(lawyer_client, case["id"])["number"] == f"{year}/1000001"


def take_number(monkeypatch, client):
    """Another invoice gets the number right after this request chose it. It is on another file:
    on PostgreSQL this request holds the lock of its own file, and waiting for it here would never end."""
    other, _ = file_with_client(client, internal_no="C-other")
    original = invoices_api.next_number
    taken = []

    def wrapper(db, auth):
        monkeypatch.setattr(invoices_api, "next_number", original)
        chosen = original(db, auth)
        taken.append(create_invoice(client, other["id"])["number"])
        return chosen

    monkeypatch.setattr(invoices_api, "next_number", wrapper)
    return taken


def test_two_automatic_numbers_at_once(lawyer_client, monkeypatch):
    case, _ = file_with_client(lawyer_client)
    year = office_today().year
    taken = take_number(monkeypatch, lawyer_client)
    invoice = create_invoice(lawyer_client, case["id"])
    assert (taken, invoice["number"]) == ([f"{year}/0001"], f"{year}/0002")
    assert len(invoice["lines"]) == 2
    assert len(lawyer_client.get("/api/invoices").json()) == 2


@pytest.mark.parametrize("change", [False, True])
def test_typed_number_taken_meanwhile_is_409(lawyer_client, monkeypatch, change):
    case, _ = file_with_client(lawyer_client)
    other, _ = file_with_client(lawyer_client, internal_no="C-other")  # another file: see take_number
    draft = create_invoice(lawyer_client, case["id"]) if change else None
    original = invoices_api.ensure_unique

    def wrapper(*args, **kwargs):
        monkeypatch.setattr(invoices_api, "ensure_unique", original)
        original(*args, **kwargs)
        create_invoice(lawyer_client, other["id"], number="A-1")

    monkeypatch.setattr(invoices_api, "ensure_unique", wrapper)
    if change:
        response = lawyer_client.patch(f"/api/invoices/{draft['id']}", json={"number": "A-1"})
    else:
        response = lawyer_client.post("/api/invoices", json={"matter_id": case["id"], "number": "A-1"})
    refused(response, "Invoice number already used")
