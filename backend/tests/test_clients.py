import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.client import Client

PERSON = {"type": "individual", "name": "أحمد خالد", "national_id": "401234567", "phone": "0599111222"}


def create(client, **overrides):
    response = client.post("/api/clients", json={**PERSON, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_clients_need_login(anon):
    assert anon.get("/api/clients").status_code == 401
    assert anon.post("/api/clients", json=PERSON).status_code == 401


def test_any_user_of_the_office_can_use_clients(lawyer_client):
    assert lawyer_client.get("/api/clients").status_code == 200


def test_create_and_get(lawyer_client, db_session, seed):
    body = create(lawyer_client, email="ahmad@example.com")
    assert body["name"] == "أحمد خالد"
    assert body["type"] == "individual"
    assert "office_id" not in body and "deleted_at" not in body
    assert lawyer_client.get(f"/api/clients/{body['id']}").json()["email"] == "ahmad@example.com"

    row = db_session.get(Client, uuid.UUID(body["id"]))
    assert row.office_id == seed["office"].id
    assert row.created_by == seed["lawyer"].id
    audit = db_session.scalar(select(AuditLog).where(AuditLog.record_id == row.id))
    assert audit.action == AuditAction.create and audit.table_name == "clients"


def test_create_validation(lawyer_client):
    assert lawyer_client.post("/api/clients", json={"name": "x"}).status_code == 422
    assert lawyer_client.post("/api/clients", json={**PERSON, "type": "alien"}).status_code == 422
    assert lawyer_client.post("/api/clients", json={**PERSON, "name": "   "}).status_code == 422
    assert lawyer_client.post("/api/clients", json={**PERSON, "email": "bad"}).status_code == 422


def test_same_national_id_is_allowed(lawyer_client):
    create(lawyer_client)
    create(lawyer_client, name="أحمد آخر")


def test_office_id_in_body_is_ignored(lawyer_client, other_client, seed):
    body = create(lawyer_client, office_id=str(seed["other_office"].id))
    assert other_client.get(f"/api/clients/{body['id']}").status_code == 404
    assert lawyer_client.get(f"/api/clients/{body['id']}").status_code == 200


def test_list_search_and_paging(lawyer_client):
    create(lawyer_client, name="بسام", phone="0599000001", national_id=None)
    create(lawyer_client, name="أحمد", phone="0599000002", national_id="999")
    create(lawyer_client, name="شركة النور", type="company", phone=None, national_id=None)
    names = [c["name"] for c in lawyer_client.get("/api/clients").json()]
    assert names == sorted(names) and len(names) == 3
    assert [c["name"] for c in lawyer_client.get("/api/clients?q=النور").json()] == ["شركة النور"]
    assert [c["name"] for c in lawyer_client.get("/api/clients?q=0001").json()] == ["بسام"]
    assert [c["name"] for c in lawyer_client.get("/api/clients?q=999").json()] == ["أحمد"]
    assert len(lawyer_client.get("/api/clients?limit=2").json()) == 2
    assert len(lawyer_client.get("/api/clients?limit=2&offset=2").json()) == 1
    assert lawyer_client.get("/api/clients?limit=201").status_code == 422
    assert lawyer_client.get("/api/clients?q=%25").json() == []


def test_list_only_shows_own_office(lawyer_client, other_client):
    create(lawyer_client)
    create(other_client, name="عميل المكتب الآخر")
    assert [c["name"] for c in lawyer_client.get("/api/clients").json()] == ["أحمد خالد"]


def test_patch(lawyer_client, db_session):
    body = create(lawyer_client)
    response = lawyer_client.patch(f"/api/clients/{body['id']}", json={"phone": "0599333444", "notes": "ملاحظة"})
    assert response.status_code == 200
    assert response.json()["phone"] == "0599333444"
    assert response.json()["name"] == "أحمد خالد"
    assert lawyer_client.patch(f"/api/clients/{body['id']}", json={"name": None}).status_code == 422
    assert lawyer_client.patch(f"/api/clients/{body['id']}", json={"national_id": None}).json()["national_id"] is None

    audits = db_session.scalars(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(body["id"]), AuditLog.action == AuditAction.update)).all()
    assert audits[0].before == {"phone": "0599111222", "notes": None}


def test_other_office_gets_404(lawyer_client, other_client):
    body = create(lawyer_client)
    url = f"/api/clients/{body['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"name": "x"}).status_code == 404
    assert other_client.delete(url).status_code == 404
    assert lawyer_client.get(url).json()["name"] == "أحمد خالد"


def test_soft_delete_keeps_the_row(lawyer_client, db_session):
    body = create(lawyer_client)
    url = f"/api/clients/{body['id']}"
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    assert lawyer_client.get("/api/clients").json() == []
    assert lawyer_client.delete(url).status_code == 404

    row = db_session.get(Client, uuid.UUID(body["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None
    actions = db_session.scalars(select(AuditLog.action).where(AuditLog.record_id == row.id)).all()
    assert AuditAction.delete in actions


def test_unknown_and_bad_ids(lawyer_client):
    assert lawyer_client.get(f"/api/clients/{uuid.uuid4()}").status_code == 404
    assert lawyer_client.get("/api/clients/not-a-uuid").status_code == 422


def test_list_totals(lawyer_client):
    # imported here because those test modules import `create` from this one
    from tests.test_cases import create as create_case
    from tests.test_office_files import create as create_office_file
    from tests.test_receipts import issued_invoice, receive
    from tests.test_invoices import create as create_invoice

    person = create(lawyer_client, name="أ")
    create(lawyer_client, name="ب")
    case = create_case(lawyer_client, client_id=person["id"], agreed_fee="1000")
    archived = create_case(lawyer_client, internal_no="Q-2", client_id=person["id"], agreed_fee="500")
    lawyer_client.post(f"/api/cases/{archived['id']}/archive")
    create_office_file(lawyer_client, client_id=person["id"], agreed_fee="300")
    lines = [{"kind": "fees", "description": "أتعاب", "amount": "1000"}]
    invoice = issued_invoice(lawyer_client, case["id"], lines=lines)
    receive(lawyer_client, person["id"], amount="400", allocations=[{"invoice_id": invoice["id"]}])
    create_invoice(lawyer_client, case["id"], lines=[{**lines[0], "amount": "999"}])

    busy, idle = lawyer_client.get("/api/clients").json()
    assert (busy["cases"], busy["agreed_fees"], busy["invoice_due"]) == (1, "1800.00", "600.00")
    assert (idle["cases"], idle["agreed_fees"], idle["invoice_due"]) == (0, "0.00", "0.00")
