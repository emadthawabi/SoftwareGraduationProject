import uuid
from decimal import Decimal

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from tests.test_attachments import add as add_attachment
from tests.test_clients import create as create_person
from tests.test_invoices import create as create_invoice, file_with_client, money


def receive(client, client_id, **body):
    response = client.post("/api/receipts", json={"client_id": client_id, "amount": "1500", **body})
    assert response.status_code == 201, response.text
    return response.json()


def issued_invoice(client, matter_id, **overrides):
    invoice = create_invoice(client, matter_id, **overrides)
    return client.post(f"/api/invoices/{invoice['id']}/issue").json()


def test_receipts_need_login(anon):
    assert anon.get("/api/receipts").status_code == 401
    assert anon.post("/api/receipts", json={"client_id": str(uuid.uuid4()), "amount": 1}).status_code == 401


def test_create_defaults(lawyer_client, db_session, seed):
    person = create_person(lawyer_client)
    receipt = receive(lawyer_client, person["id"], reference="شيك 1234")
    assert receipt["received_on"] == office_today().isoformat() and receipt["method"] == "cash"
    assert receipt["received_by_id"] == str(seed["lawyer"].id) and receipt["received_by_name"] == "lawyer"
    assert receipt["client_name"] == person["name"] and receipt["entry_status"] == "posted"
    assert money(receipt["allocated"]) == 0 and money(receipt["unallocated"]) == Decimal("1500")
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(receipt["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "receipts"


def test_validation(lawyer_client, other_client, seed):
    person = create_person(lawyer_client)
    foreign = create_person(other_client)
    url = "/api/receipts"
    for bad in ({"amount": 0}, {"amount": "1.001"}, {"method": "gold"}, {"client_id": foreign["id"]},
                {"client_id": str(uuid.uuid4())}, {"received_by_id": str(seed["other_admin"].id)},
                {"allocations": [{"amount": 1}]},
                {"allocations": [{"invoice_id": str(uuid.uuid4()), "invoice_line_id": str(uuid.uuid4())}]}):
        assert lawyer_client.post(url, json={"client_id": person["id"], "amount": 10, **bad}).status_code == 422, bad


def test_receipt_attachment_rules(lawyer_client):
    case, person = file_with_client(lawyer_client)
    other = create_person(lawyer_client, name="عميل آخر", national_id="409999999")
    own = add_attachment(lawyer_client, f"/api/clients/{person['id']}/attachments")["id"]
    general = add_attachment(lawyer_client)["id"]
    others = add_attachment(lawyer_client, f"/api/clients/{other['id']}/attachments")["id"]
    on_file = add_attachment(lawyer_client, f"/api/matters/{case['id']}/attachments")["id"]
    for good in (own, general):
        assert receive(lawyer_client, person["id"], receipt_attachment_id=good)["receipt_attachment_id"] == good
    for bad in (others, on_file):
        response = lawyer_client.post("/api/receipts", json={"client_id": person["id"], "amount": 1,
                                                             "receipt_attachment_id": bad})
        assert response.status_code == 422


def test_update(lawyer_client):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    receipt = receive(lawyer_client, person["id"], allocations=[{"invoice_id": invoice["id"], "amount": "1200"}])
    url = f"/api/receipts/{receipt['id']}"
    assert lawyer_client.patch(url, json={"amount": "1100"}).status_code == 409
    changed = lawyer_client.patch(url, json={"amount": "1300", "method": "cheque", "reference": "شيك 77"})
    assert changed.status_code == 200 and money(changed.json()["unallocated"]) == Decimal("100")
    for field in ("amount", "received_on", "method"):
        assert lawyer_client.patch(url, json={field: None}).status_code == 422, field
    assert lawyer_client.patch(url, json={"client_id": str(uuid.uuid4())}).json()["client_id"] == person["id"]


def test_void_releases_allocations(lawyer_client, db_session):
    case, person = file_with_client(lawyer_client)
    invoice = issued_invoice(lawyer_client, case["id"])
    receipt = receive(lawyer_client, person["id"], allocations=[{"invoice_id": invoice["id"]}])
    assert lawyer_client.get(f"/api/invoices/{invoice['id']}").json()["payment_status"] == "paid"
    url = f"/api/receipts/{receipt['id']}"
    voided = lawyer_client.post(f"{url}/void", json={"reason": "شيك مرتجع"})
    assert voided.status_code == 200
    body = voided.json()
    assert body["entry_status"] == "voided" and body["allocations"] == []
    assert money(body["allocated"]) == 0 and money(body["unallocated"]) == 0
    assert lawyer_client.get(f"/api/invoices/{invoice['id']}").json()["payment_status"] == "unpaid"
    audit = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(receipt["id"]), AuditLog.action == AuditAction.update))
    assert audit.after == {"entry_status": "voided", "void_reason": "شيك مرتجع"}
    assert lawyer_client.post(f"{url}/void").status_code == 200
    assert lawyer_client.patch(url, json={"reference": "x"}).status_code == 409
    assert lawyer_client.post(f"{url}/allocations", json={"invoice_id": invoice["id"]}).status_code == 409
    assert lawyer_client.delete(url).status_code == 405


def test_list_filters(lawyer_client):
    case, person = file_with_client(lawyer_client)
    other = create_person(lawyer_client, name="عميل آخر", national_id="409999999")
    invoice = issued_invoice(lawyer_client, case["id"])
    full = receive(lawyer_client, person["id"], amount="1500", allocations=[{"invoice_id": invoice["id"]}],
                   received_on="2026-11-01")
    spare = receive(lawyer_client, person["id"], amount="300", method="transfer", received_on="2026-11-10")
    voided = receive(lawyer_client, other["id"], amount="50", received_on="2026-11-20")
    lawyer_client.post(f"/api/receipts/{voided['id']}/void")
    ids = lambda query="": [x["id"] for x in lawyer_client.get(f"/api/receipts{query}").json()]
    assert ids() == [voided["id"], spare["id"], full["id"]]
    assert ids(f"?client_id={person['id']}") == [spare["id"], full["id"]]
    assert ids("?method=transfer") == [spare["id"]]
    assert ids("?status=voided") == [voided["id"]]
    assert ids("?unallocated=true") == [spare["id"]]
    assert ids("?from=2026-11-05&to=2026-11-15") == [spare["id"]]


def test_other_office_gets_404(lawyer_client, other_client):
    person = create_person(lawyer_client)
    receipt = receive(lawyer_client, person["id"])
    url = f"/api/receipts/{receipt['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"reference": "x"}).status_code == 404
    assert other_client.post(f"{url}/void").status_code == 404
    assert other_client.post(f"{url}/allocations", json={"invoice_id": str(uuid.uuid4())}).status_code == 404
    assert other_client.get("/api/receipts").json() == []
