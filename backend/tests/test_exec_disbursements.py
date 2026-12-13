import uuid
from decimal import Decimal

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.office import User
from tests.test_attachments import add as add_attachment
from tests.test_clients import create as create_person
from tests.test_execs import create as create_exec, money
from tests.test_exec_payments import pay


def file_with_money(client, collected=5000):
    person = create_person(client)
    item = create_exec(client, client_id=person["id"])
    pay(client, item["id"], amount=collected)
    return item, person


def hand(client, exec_id, **body):
    response = client.post(f"/api/execs/{exec_id}/disbursements", json={"amount": 1000, **body})
    assert response.status_code == 201, response.text
    return response.json()


def test_disbursements_need_login(anon, lawyer_client):
    item, _ = file_with_money(lawyer_client)
    assert anon.get(f"/api/execs/{item['id']}/disbursements").status_code == 401
    assert anon.post(f"/api/execs/{item['id']}/disbursements", json={"amount": 1}).status_code == 401


def test_defaults_and_instalments(lawyer_client, db_session, seed):
    item, person = file_with_money(lawyer_client)
    first = hand(lawyer_client, item["id"], amount=3000, handed_on="2026-11-01", method="cash")
    assert first["client_id"] == person["id"] and first["client_name"] == person["name"]
    assert first["handled_by_id"] == str(seed["lawyer"].id) and first["handled_by_name"] == "lawyer"
    second = hand(lawyer_client, item["id"], amount=2000, handed_on="2026-11-20", method="cheque",
                  handled_by_id=str(seed["admin"].id))
    assert second["handled_by_name"] == "admin"
    listed = [d["id"] for d in lawyer_client.get(f"/api/execs/{item['id']}/disbursements").json()]
    assert listed == [first["id"], second["id"]]
    got = lawyer_client.get(f"/api/execs/{item['id']}").json()
    assert money(got["handed_over"]) == Decimal("5000") and money(got["not_handed_over"]) == 0
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == uuid.UUID(first["id"])))
    assert audit.action == AuditAction.create and audit.table_name == "exec_disbursements"


def test_cannot_hand_over_more_than_collected(lawyer_client):
    item, _ = file_with_money(lawyer_client, collected=5000)
    url = f"/api/execs/{item['id']}/disbursements"
    assert lawyer_client.post(url, json={"amount": "5000.01"}).status_code == 422
    part = hand(lawyer_client, item["id"], amount=4000)
    assert lawyer_client.post(url, json={"amount": 1001}).status_code == 422
    assert lawyer_client.patch(f"/api/exec-disbursements/{part['id']}", json={"amount": 5001}).status_code == 422
    assert lawyer_client.patch(f"/api/exec-disbursements/{part['id']}", json={"amount": 5000}).status_code == 200
    assert money(lawyer_client.get(f"/api/execs/{item['id']}").json()["handed_over"]) == Decimal("5000")


def test_client_rules(lawyer_client, other_client):
    item, person = file_with_money(lawyer_client)
    url = f"/api/execs/{item['id']}/disbursements"
    stranger = create_person(lawyer_client, name="عميل آخر", national_id="409999999")
    foreign = create_person(other_client)
    for client_id in (stranger["id"], foreign["id"], str(uuid.uuid4())):
        assert lawyer_client.post(url, json={"amount": 1, "client_id": client_id}).status_code == 422
    lawyer_client.post(f"/api/matters/{item['id']}/clients", json={"client_id": stranger["id"]})
    second = hand(lawyer_client, item["id"], amount=10, client_id=stranger["id"])
    assert second["client_name"] == "عميل آخر"
    patch = f"/api/exec-disbursements/{second['id']}"
    assert lawyer_client.patch(patch, json={"client_id": person["id"]}).json()["client_id"] == person["id"]
    assert lawyer_client.patch(patch, json={"client_id": foreign["id"]}).status_code == 422
    assert lawyer_client.patch(patch, json={"client_id": None}).status_code == 422
    bare = create_exec(lawyer_client, internal_no="T-2")
    pay(lawyer_client, bare["id"], amount=100)
    response = lawyer_client.post(f"/api/execs/{bare['id']}/disbursements", json={"amount": 1})
    assert response.status_code == 422 and "principal client" in response.json()["detail"]


def test_handled_by_and_other_rules(lawyer_client, db_session, seed):
    item, _ = file_with_money(lawyer_client)
    url = f"/api/execs/{item['id']}/disbursements"
    assert lawyer_client.post(url, json={"amount": 1, "handled_by_id": str(seed["other_admin"].id)}).status_code == 422
    assert lawyer_client.post(url, json={"amount": 1, "method": "bitcoin"}).status_code == 422
    assert lawyer_client.post(url, json={"amount": 0}).status_code == 422
    own = add_attachment(lawyer_client, f"/api/matters/{item['id']}/attachments")["id"]
    general = add_attachment(lawyer_client)["id"]
    assert lawyer_client.post(url, json={"amount": 1, "receipt_attachment_id": general}).status_code == 422
    done = hand(lawyer_client, item["id"], receipt_attachment_id=own, handled_by_id=str(seed["admin"].id))
    user = db_session.get(User, seed["admin"].id)
    user.is_active = False
    db_session.commit()
    patch = f"/api/exec-disbursements/{done['id']}"
    assert lawyer_client.patch(patch, json={"notes": "سُلّم باليد"}).status_code == 200
    assert lawyer_client.patch(patch, json={"handled_by_id": str(seed["other_admin"].id)}).status_code == 422


def test_delete_and_pending_handover_filter(lawyer_client):
    item, _ = file_with_money(lawyer_client, collected=1000)
    other = create_exec(lawyer_client, internal_no="T-9")
    done = hand(lawyer_client, item["id"], amount=1000)
    ids = lambda: [x["id"] for x in lawyer_client.get("/api/execs?pending_handover=true").json()]
    assert ids() == []
    url = f"/api/exec-disbursements/{done['id']}"
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    assert ids() == [item["id"]]
    assert other["id"] not in ids()


def test_other_office_gets_404(lawyer_client, other_client):
    item, _ = file_with_money(lawyer_client)
    done = hand(lawyer_client, item["id"])
    url = f"/api/exec-disbursements/{done['id']}"
    assert other_client.get(f"/api/execs/{item['id']}/disbursements").status_code == 404
    assert other_client.post(f"/api/execs/{item['id']}/disbursements", json={"amount": 1}).status_code == 404
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"amount": 1}).status_code == 404
    assert other_client.delete(url).status_code == 404
