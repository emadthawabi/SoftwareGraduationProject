import uuid

from app.api.common import office_today
from app.models.shared import RequiredItem
from tests.test_cases import create as create_case

ITEM = {"text": "صورة مصدقة عن الحكم", "due_on": "2026-11-10"}


def add(client, matter_id, **overrides):
    response = client.post(f"/api/matters/{matter_id}/required", json={**ITEM, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_required_need_login(anon, lawyer_client):
    case = create_case(lawyer_client)
    assert anon.get(f"/api/matters/{case['id']}/required").status_code == 401
    assert anon.post(f"/api/matters/{case['id']}/required", json=ITEM).status_code == 401


def test_create_and_validation(lawyer_client):
    case = create_case(lawyer_client)
    item = add(lawyer_client, case["id"])
    assert item["status"] == "pending" and item["received_on"] is None and item["attachment_id"] is None
    url = f"/api/matters/{case['id']}/required"
    assert lawyer_client.post(url, json={"due_on": "2026-11-10"}).status_code == 422
    assert lawyer_client.post(url, json={**ITEM, "status": "lost"}).status_code == 422


def test_list_order(lawyer_client):
    case = create_case(lawyer_client)
    undated = add(lawyer_client, case["id"], due_on=None)
    received = add(lawyer_client, case["id"], due_on="2026-01-01", status="received")
    later = add(lawyer_client, case["id"], due_on="2026-12-01")
    sooner = add(lawyer_client, case["id"], due_on="2026-11-01")
    ids = [i["id"] for i in lawyer_client.get(f"/api/matters/{case['id']}/required").json()]
    assert ids == [sooner["id"], later["id"], undated["id"], received["id"]]


def test_tick_fills_and_clears_the_date(lawyer_client):
    case = create_case(lawyer_client)
    item = add(lawyer_client, case["id"])
    url = f"/api/required/{item['id']}"
    ticked = lawyer_client.patch(url, json={"status": "received"}).json()
    assert ticked["received_on"] == office_today().isoformat()
    unticked = lawyer_client.patch(url, json={"status": "pending"}).json()
    assert unticked["received_on"] is None
    dated = lawyer_client.patch(url, json={"status": "received", "received_on": "2026-11-05"}).json()
    assert dated["received_on"] == "2026-11-05"
    assert add(lawyer_client, case["id"], status="received", received_on="2026-10-01")["received_on"] == "2026-10-01"
    assert lawyer_client.patch(url, json={"status": None}).status_code == 422


def test_other_office_deleted_file_and_soft_delete(lawyer_client, other_client, db_session):
    case = create_case(lawyer_client)
    item = add(lawyer_client, case["id"])
    url = f"/api/required/{item['id']}"
    assert other_client.get(f"/api/matters/{case['id']}/required").status_code == 404
    assert other_client.patch(url, json={"status": "received"}).status_code == 404
    assert other_client.delete(url).status_code == 404

    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(f"/api/matters/{case['id']}/required").json() == []
    row = db_session.get(RequiredItem, uuid.UUID(item["id"]))
    db_session.refresh(row)
    assert row.deleted_at is not None

    kept = add(lawyer_client, case["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/required/{kept['id']}").status_code == 404
