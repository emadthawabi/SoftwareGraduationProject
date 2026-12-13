import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from tests.test_execs import create as create_exec

DEBTOR = {"name": "شركة الأفق للتجارة", "address": "نابلس - شارع فيصل"}


def add(client, exec_id, **overrides):
    response = client.post(f"/api/execs/{exec_id}/debtors", json={**DEBTOR, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_debtors_need_login(anon, lawyer_client):
    item = create_exec(lawyer_client)
    assert anon.get(f"/api/execs/{item['id']}/debtors").status_code == 401
    assert anon.post(f"/api/execs/{item['id']}/debtors", json=DEBTOR).status_code == 401


def test_crud_and_order(lawyer_client, db_session):
    item = create_exec(lawyer_client, debtor_name="المدين الأول")
    second = add(lawyer_client, item["id"])
    names = {d["name"] for d in lawyer_client.get(f"/api/execs/{item['id']}/debtors").json()}
    assert names == {"المدين الأول", DEBTOR["name"]}
    assert {d["name"] for d in lawyer_client.get(f"/api/execs/{item['id']}").json()["debtors"]} == names
    url = f"/api/debtors/{second['id']}"
    assert lawyer_client.get(url).json()["address"] == DEBTOR["address"]
    assert lawyer_client.patch(url, json={"notes": "لديه أموال منقولة"}).json()["notes"] == "لديه أموال منقولة"
    assert lawyer_client.patch(url, json={"name": None}).status_code == 422
    assert lawyer_client.post(f"/api/execs/{item['id']}/debtors", json={"name": ""}).status_code == 422
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    actions = set(db_session.scalars(select(AuditLog.action).where(AuditLog.record_id == uuid.UUID(second["id"]))))
    assert actions == {AuditAction.create, AuditAction.update, AuditAction.delete}


def test_unknown_or_deleted_file(lawyer_client):
    assert lawyer_client.post(f"/api/execs/{uuid.uuid4()}/debtors", json=DEBTOR).status_code == 404
    item = create_exec(lawyer_client)
    debtor = add(lawyer_client, item["id"])
    lawyer_client.delete(f"/api/execs/{item['id']}")
    assert lawyer_client.get(f"/api/debtors/{debtor['id']}").status_code == 404
    assert lawyer_client.get(f"/api/execs/{item['id']}/debtors").status_code == 404


def test_other_office_gets_404(lawyer_client, other_client):
    item = create_exec(lawyer_client)
    debtor = add(lawyer_client, item["id"])
    assert other_client.get(f"/api/execs/{item['id']}/debtors").status_code == 404
    assert other_client.post(f"/api/execs/{item['id']}/debtors", json=DEBTOR).status_code == 404
    assert other_client.get(f"/api/debtors/{debtor['id']}").status_code == 404
    assert other_client.patch(f"/api/debtors/{debtor['id']}", json={"name": "x"}).status_code == 404
    assert other_client.delete(f"/api/debtors/{debtor['id']}").status_code == 404
