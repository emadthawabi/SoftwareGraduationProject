import uuid
from decimal import Decimal

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from tests.test_attachments import add as add_attachment
from tests.test_clients import create as create_person
from tests.test_execs import create as create_exec, money


def pay(client, exec_id, **body):
    response = client.post(f"/api/execs/{exec_id}/payments", json={"amount": 5000, **body})
    assert response.status_code == 201, response.text
    return response.json()


def test_payments_need_login(anon, lawyer_client):
    item = create_exec(lawyer_client)
    assert anon.get(f"/api/execs/{item['id']}/payments").status_code == 401
    assert anon.post(f"/api/execs/{item['id']}/payments", json={"amount": 1}).status_code == 401


def test_create_list_and_totals(lawyer_client, db_session):
    item = create_exec(lawyer_client)
    later = pay(lawyer_client, item["id"], paid_on="2026-10-10", notes="الدفعة الثانية")
    first = pay(lawyer_client, item["id"], amount="2500.5", paid_on="2026-09-01")
    assert money(first["amount"]) == Decimal("2500.50")
    listed = [p["id"] for p in lawyer_client.get(f"/api/execs/{item['id']}/payments").json()]
    assert listed == [first["id"], later["id"]]
    got = lawyer_client.get(f"/api/execs/{item['id']}").json()
    assert money(got["collected"]) == Decimal("7500.50")
    assert money(got["remaining"]) == Decimal("17499.50")
    assert money(got["not_handed_over"]) == Decimal("7500.50")
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(first["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "exec_pay"


def test_remaining_never_below_zero(lawyer_client):
    item = create_exec(lawyer_client, value="1000")
    pay(lawyer_client, item["id"], amount=1500)
    assert money(lawyer_client.get(f"/api/execs/{item['id']}").json()["remaining"]) == 0


def test_validation(lawyer_client):
    item = create_exec(lawyer_client)
    url = f"/api/execs/{item['id']}/payments"
    for bad in ({"amount": 0}, {"amount": -3}, {"amount": "1.001"}, {"paid_on": "2026-02-30"}):
        assert lawyer_client.post(url, json={"amount": 10, **bad}).status_code == 422, bad
    payment = pay(lawyer_client, item["id"])
    for field in ("amount", "paid_on"):
        assert lawyer_client.patch(f"/api/exec-payments/{payment['id']}", json={field: None}).status_code == 422
    assert lawyer_client.post(f"/api/execs/{uuid.uuid4()}/payments", json={"amount": 1}).status_code == 404


def test_receipt_must_belong_to_the_file(lawyer_client):
    item = create_exec(lawyer_client)
    other = create_exec(lawyer_client, internal_no="T-2")
    own = add_attachment(lawyer_client, f"/api/matters/{item['id']}/attachments")["id"]
    foreign = add_attachment(lawyer_client, f"/api/matters/{other['id']}/attachments")["id"]
    general = add_attachment(lawyer_client)["id"]
    url = f"/api/execs/{item['id']}/payments"
    for wrong in (foreign, general):
        assert lawyer_client.post(url, json={"amount": 1, "receipt_attachment_id": wrong}).status_code == 422
    payment = pay(lawyer_client, item["id"], receipt_attachment_id=own)
    assert payment["receipt_attachment_id"] == own
    patch = f"/api/exec-payments/{payment['id']}"
    assert lawyer_client.patch(patch, json={"receipt_attachment_id": foreign}).status_code == 422
    lawyer_client.delete(f"/api/attachments/{own}")
    assert lawyer_client.get(patch).json()["receipt_attachment_id"] is None


def test_cannot_go_below_handed_over(lawyer_client):
    person = create_person(lawyer_client)
    item = create_exec(lawyer_client, client_id=person["id"])
    big = pay(lawyer_client, item["id"], amount=5000)
    small = pay(lawyer_client, item["id"], amount=1000)
    lawyer_client.post(f"/api/execs/{item['id']}/disbursements", json={"amount": 4500})
    assert lawyer_client.patch(f"/api/exec-payments/{big['id']}", json={"amount": 3000}).status_code == 409
    assert lawyer_client.delete(f"/api/exec-payments/{big['id']}").status_code == 409
    assert lawyer_client.patch(f"/api/exec-payments/{big['id']}", json={"amount": 3500}).status_code == 200
    assert lawyer_client.delete(f"/api/exec-payments/{small['id']}").status_code == 409
    assert lawyer_client.patch(f"/api/exec-payments/{big['id']}", json={"notes": "x"}).status_code == 200
    got = lawyer_client.get(f"/api/execs/{item['id']}").json()
    assert money(got["collected"]) == Decimal("4500") and money(got["not_handed_over"]) == 0


def test_delete(lawyer_client, db_session):
    item = create_exec(lawyer_client)
    payment = pay(lawyer_client, item["id"])
    url = f"/api/exec-payments/{payment['id']}"
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    assert money(lawyer_client.get(f"/api/execs/{item['id']}").json()["collected"]) == 0
    audit = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(payment["id"]), AuditLog.action == AuditAction.delete))
    assert audit is not None


def test_other_office_gets_404(lawyer_client, other_client):
    item = create_exec(lawyer_client)
    payment = pay(lawyer_client, item["id"])
    url = f"/api/exec-payments/{payment['id']}"
    assert other_client.get(f"/api/execs/{item['id']}/payments").status_code == 404
    assert other_client.post(f"/api/execs/{item['id']}/payments", json={"amount": 1}).status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"amount": 1}).status_code == 404
    assert other_client.delete(url).status_code == 404
