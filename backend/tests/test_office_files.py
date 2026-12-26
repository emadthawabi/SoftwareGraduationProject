import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.api.common import office_today
from app.models.audit import AuditAction, AuditLog
from app.models.office_file import CompanyDetails, LandDetails
from tests.test_cases import create as create_case
from tests.test_clients import create as create_person

GENERAL = {"title": "استشارة حول عقد توريد", "internal_no": "M-001", "classification": "استشارة قانونية"}
COMPANY = {"title": "شركة النور للمقاولات", "internal_no": "M-002", "kind": "company",
           "classification": "تأسيس شركة", "agreed_fee": "3000",
           "company": {"registration_no": "562012345", "company_type": "ذات مسؤولية محدودة",
                       "legal_status": "being_formed"}}
LAND = {"title": "نقل ملكية أرض حوارة", "internal_no": "M-003", "kind": "land", "classification": "نقل ملكية",
        "land": {"parcel_no": "45", "basin_no": "12", "area_name": "حوارة", "size": "1500",
                 "registry_office": "دائرة تسجيل أراضي نابلس"}}


def create(client, body=GENERAL, **overrides):
    response = client.post("/api/office-files", json={**body, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_office_files_need_login(anon):
    assert anon.get("/api/office-files").status_code == 401
    assert anon.post("/api/office-files", json=GENERAL).status_code == 401


def test_create_general(lawyer_client, db_session, seed):
    person = create_person(lawyer_client)
    item = create(lawyer_client, client_id=person["id"], lawyer_id=str(seed["lawyer"].id))
    assert item["kind"] == "general" and item["status"] == "open"
    assert item["opened_on"] == office_today().isoformat()
    assert item["company"] is None and item["land"] is None
    assert item["principal_client"]["id"] == person["id"]
    assert item["principal_lawyer"]["id"] == str(seed["lawyer"].id)
    assert item["tasks_total"] == 0 and item["papers_total"] == 0 and Decimal(item["paid_fees"]) == 0
    assert Decimal(item["fee_paid"]) == 0
    tables = set(db_session.scalars(select(AuditLog.table_name).where(
        AuditLog.record_id == uuid.UUID(item["id"]), AuditLog.action == AuditAction.create)))
    assert tables == {"matters", "ofiles"}


def test_create_company_and_land(lawyer_client, db_session):
    company = create(lawyer_client, COMPANY)
    assert company["company"]["company_name"] == COMPANY["title"]
    assert company["company"]["registration_no"] == "562012345"
    assert company["company"]["legal_status"] == "being_formed" and company["land"] is None
    named = create(lawyer_client, COMPANY, internal_no="M-020", company={"company_name": "النور م.خ.م"})
    assert named["company"]["company_name"] == "النور م.خ.م"
    bare = create(lawyer_client, COMPANY, internal_no="M-021", company=None)
    assert bare["company"]["company_name"] == COMPANY["title"]
    assert db_session.get(CompanyDetails, uuid.UUID(bare["id"])) is not None
    land = create(lawyer_client, LAND)
    assert land["land"]["parcel_no"] == "45" and Decimal(land["land"]["size"]) == Decimal("1500")
    empty_land = create(lawyer_client, LAND, internal_no="M-030", land=None)
    assert empty_land["land"]["parcel_no"] is None
    assert db_session.get(LandDetails, uuid.UUID(empty_land["id"])) is not None


def test_create_validation(lawyer_client):
    url = "/api/office-files"
    for bad in ({"title": ""}, {"internal_no": None}, {"kind": "car"}, {"status": "on_hold"},
                {"company": {"company_name": "x"}}, {"land": {"parcel_no": "1"}},
                {"opened_on": "2026-05-01", "closed_on": "2026-04-01"}, {"agreed_fee": -1},
                {"client_id": str(uuid.uuid4())}):
        assert lawyer_client.post(url, json={**GENERAL, **bad}).status_code == 422, bad
    assert lawyer_client.post(url, json={**COMPANY, "land": {"parcel_no": "1"}}).status_code == 422
    assert lawyer_client.post(url, json={**LAND, "land": {"size": -5}}).status_code == 422
    assert lawyer_client.post(url, json={**COMPANY, "company": {"legal_status": "bankrupt"}}).status_code == 422
    create(lawyer_client)
    assert lawyer_client.post(url, json=GENERAL).status_code == 409
    create_case(lawyer_client, internal_no="C-1")
    assert lawyer_client.post(url, json={**GENERAL, "internal_no": "C-1"}).status_code == 409


def test_computed_fields(lawyer_client):
    item = create(lawyer_client, COMPANY)
    matter = f"/api/matters/{item['id']}"
    yesterday = (office_today() - timedelta(days=1)).isoformat()
    lawyer_client.post(f"{matter}/tasks", json={"text": "مراجعة العقد", "status": "done"})
    lawyer_client.post(f"{matter}/tasks", json={"text": "إعداد مذكرة", "due_on": yesterday})
    lawyer_client.post(f"{matter}/tasks", json={"text": "تقديم لاحق", "kind": "upcoming_procedure",
                                                "due_on": "2027-01-10"})
    soon = lawyer_client.post(f"{matter}/tasks", json={"text": "إيداع رأس المال", "kind": "upcoming_procedure",
                                                       "due_on": "2026-11-27"}).json()
    lawyer_client.post(f"{matter}/required", json={"text": "صور الهويات", "status": "received"})
    lawyer_client.post(f"{matter}/required", json={"text": "سند إيداع رأس المال"})
    lawyer_client.post(f"{matter}/expenses", json={"description": "رسوم حجز الاسم", "amount": 100, "kind": "paid_fee"})
    lawyer_client.post(f"{matter}/expenses", json={"description": "رسوم التسجيل", "amount": 450, "kind": "paid_fee"})
    lawyer_client.post(f"{matter}/expenses", json={"description": "تصوير", "amount": 20})
    got = lawyer_client.get(f"/api/office-files/{item['id']}").json()
    assert got["next_action"] == {"id": soon["id"], "text": "إيداع رأس المال", "due_on": "2026-11-27"}
    assert (got["tasks_done"], got["tasks_total"]) == (1, 4)
    assert got["overdue_tasks"] == 2
    assert (got["papers_received"], got["papers_total"]) == (1, 2)
    assert Decimal(got["paid_fees"]) == Decimal("550")


def test_fee_paid(lawyer_client):
    person = create_person(lawyer_client)
    item = create(lawyer_client, COMPANY, client_id=person["id"])
    other = create(lawyer_client, LAND)
    loose = lawyer_client.post(f"/api/matters/{item['id']}/fee-installments", json={"amount": "1000"}).json()
    response = lawyer_client.post("/api/receipts", json={"client_id": person["id"], "amount": "600",
                                  "allocations": [{"fee_installment_id": loose["id"], "amount": "600"}]})
    assert response.status_code == 201, response.text
    receipt = response.json()
    lawyer_client.post(f"/api/matters/{item['id']}/expenses",
                       json={"description": "رسوم التسجيل", "amount": 100, "kind": "paid_fee"})
    got = lawyer_client.get(f"/api/office-files/{item['id']}").json()
    assert Decimal(got["fee_paid"]) == Decimal("600") and Decimal(got["paid_fees"]) == Decimal("100")
    finance = lawyer_client.get(f"/api/matters/{item['id']}/finance").json()
    assert Decimal(finance["fee_paid"]) == Decimal(got["fee_paid"])
    listed = {x["id"]: Decimal(x["fee_paid"]) for x in lawyer_client.get("/api/office-files").json()}
    assert listed == {item["id"]: Decimal("600"), other["id"]: Decimal("0")}
    assert lawyer_client.post(f"/api/receipts/{receipt['id']}/void").status_code == 200
    assert Decimal(lawyer_client.get(f"/api/office-files/{item['id']}").json()["fee_paid"]) == 0


def test_list_filters_and_search(lawyer_client, seed):
    person = create_person(lawyer_client)
    general = create(lawyer_client, client_id=person["id"])
    company = create(lawyer_client, COMPANY, lawyer_id=str(seed["lawyer"].id))
    land = create(lawyer_client, LAND, status="closed")
    archived = create(lawyer_client, internal_no="M-099")
    lawyer_client.post(f"/api/office-files/{archived['id']}/archive")
    lawyer_client.post(f"/api/matters/{land['id']}/tasks", json={"text": "قيد أرض", "assignee_id": str(seed["admin"].id)})
    ids = lambda query="": {x["id"] for x in lawyer_client.get(f"/api/office-files{query}").json()}
    assert ids() == {general["id"], company["id"], land["id"]}
    assert ids("?archived=true") == {archived["id"]}
    assert ids("?kind=company") == {company["id"]}
    assert ids("?status=closed") == {land["id"]}
    assert ids(f"?lawyer_id={seed['lawyer'].id}") == {company["id"]}
    assert ids(f"?lawyer_id={seed['admin'].id}") == {land["id"]}
    assert ids(f"?client_id={person['id']}") == {general["id"]}
    assert ids(f"?q={person['name']}") == {general["id"]}
    assert ids("?q=562012345") == {company["id"]}
    assert ids("?q=حوارة") == {land["id"]}
    assert ids("?q=استشارة") == {general["id"]}
    assert ids("?q=%") == set()
    assert lawyer_client.get("/api/office-files?kind=car").status_code == 422


def test_update(lawyer_client, db_session):
    company = create(lawyer_client, COMPANY)
    url = f"/api/office-files/{company['id']}"
    changed = lawyer_client.patch(url, json={"status": "closed", "closed_on": office_today().isoformat(),
                                             "company": {"legal_status": "registered", "registered_on": "2026-12-01"}})
    assert changed.status_code == 200
    body = changed.json()
    assert body["status"] == "closed" and body["company"]["legal_status"] == "registered"
    assert body["company"]["registration_no"] == "562012345"
    update = db_session.scalar(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(company["id"]), AuditLog.table_name == "comp_details",
        AuditLog.action == AuditAction.update))
    assert update.after == {"legal_status": "registered", "registered_on": "2026-12-01"}
    assert lawyer_client.patch(url, json={"kind": "land"}).status_code == 422
    assert lawyer_client.patch(url, json={"kind": "company", "notes": "ok"}).status_code == 200
    assert lawyer_client.patch(url, json={"land": {"parcel_no": "1"}}).status_code == 422
    assert lawyer_client.patch(url, json={"company": {"company_name": None}}).status_code == 422
    assert lawyer_client.patch(url, json={"company": None}).status_code == 422
    assert lawyer_client.patch(url, json={"status": "on_hold"}).status_code == 422
    for field in ("title", "internal_no", "status"):
        assert lawyer_client.patch(url, json={field: None}).status_code == 422, field
    land = create(lawyer_client, LAND)
    moved = lawyer_client.patch(f"/api/office-files/{land['id']}", json={"land": {"size": "2000.5", "basin_no": None}})
    assert Decimal(moved.json()["land"]["size"]) == Decimal("2000.50") and moved.json()["land"]["basin_no"] is None
    assert lawyer_client.patch(url, json={"internal_no": "M-003"}).status_code == 409


def test_archive_delete_and_type_separation(lawyer_client, db_session):
    item = create(lawyer_client, LAND)
    case = create_case(lawyer_client)
    url = f"/api/office-files/{item['id']}"
    assert lawyer_client.get(f"/api/office-files/{case['id']}").status_code == 404
    assert lawyer_client.get(f"/api/cases/{item['id']}").status_code == 404
    assert lawyer_client.get(f"/api/execs/{item['id']}").status_code == 404
    first = lawyer_client.post(f"{url}/archive").json()["archived_at"]
    assert first and lawyer_client.post(f"{url}/archive").json()["archived_at"] == first
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    assert db_session.get(LandDetails, uuid.UUID(item["id"])).deleted_at is not None
    assert lawyer_client.get(f"/api/matters/{item['id']}/tasks").status_code == 404


def test_other_office_gets_404(lawyer_client, other_client):
    item = create(lawyer_client, COMPANY)
    url = f"/api/office-files/{item['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"notes": "x"}).status_code == 404
    assert other_client.delete(url).status_code == 404
    assert other_client.post(f"{url}/archive").status_code == 404
    assert other_client.get("/api/office-files").json() == []
    assert other_client.post("/api/office-files", json=COMPANY).status_code == 201
