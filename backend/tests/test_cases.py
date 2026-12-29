import uuid

from sqlalchemy import func, select

from app.models.audit import AuditAction, AuditLog
from app.models.case import Case
from app.models.matter import Matter
from tests.conftest import login, make_user, new_client
from tests.test_clients import create as create_person

CASE = {
    "title": "نزاع ميراث",
    "internal_no": "2026/001",
    "opened_on": "2026-01-10",
    "agreed_fee": "1500.50",
    "case_type": "personal_status",
    "claim_value": "20000",
    "fees_payer": "client",
}


def create(client, **overrides):
    response = client.post("/api/cases", json={**CASE, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_cases_need_login(anon):
    assert anon.get("/api/cases").status_code == 401
    assert anon.post("/api/cases", json=CASE).status_code == 401


def test_password_change_required_blocks_cases(seed, db_session):
    make_user(db_session, seed["office"], "fresh@example.com", "lawyer", must_change_password=True)
    db_session.commit()
    client = new_client()
    login(client, "fresh@example.com")
    assert client.get("/api/cases").status_code == 403


def test_create_makes_matter_and_case_together(lawyer_client, db_session, seed):
    body = create(lawyer_client)
    assert body["title"] == "نزاع ميراث"
    assert body["status"] == "open"
    assert body["currency"] == "ILS"
    assert body["agreed_fee"] == "1500.50"
    assert body["case_type"] == "personal_status"
    assert body["archived_at"] is None
    assert "office_id" not in body and "deleted_at" not in body

    case_id = uuid.UUID(body["id"])
    matter = db_session.get(Matter, case_id)
    assert matter.type.value == "case" and matter.office_id == seed["office"].id
    assert db_session.get(Case, case_id).created_by == seed["lawyer"].id
    tables = db_session.scalars(select(AuditLog.table_name).where(AuditLog.record_id == case_id)).all()
    assert sorted(tables) == ["cases", "matters"]


def test_currency_cannot_be_sent(lawyer_client):
    assert create(lawyer_client, currency="USD")["currency"] == "ILS"


def test_create_validation(lawyer_client):
    assert lawyer_client.post("/api/cases", json={"title": "بدون رقم"}).status_code == 422
    assert lawyer_client.post("/api/cases", json={**CASE, "case_type": "space"}).status_code == 422
    assert lawyer_client.post("/api/cases", json={**CASE, "agreed_fee": "-1"}).status_code == 422
    assert lawyer_client.post("/api/cases", json={**CASE, "claim_value": "1.234"}).status_code == 422
    assert lawyer_client.post("/api/cases", json={**CASE, "opened_on": "not-a-date"}).status_code == 422
    early = lawyer_client.post("/api/cases", json={**CASE, "closed_on": "2026-01-01"})
    assert early.status_code == 422


def test_duplicate_internal_no_is_409_and_saves_nothing(lawyer_client, db_session):
    create(lawyer_client)
    assert lawyer_client.post("/api/cases", json={**CASE, "title": "أخرى"}).status_code == 409
    assert db_session.scalar(select(func.count()).select_from(Matter)) == 1
    assert db_session.scalar(select(func.count()).select_from(Case)) == 1


def test_same_internal_no_in_another_office_is_fine(lawyer_client, other_client):
    create(lawyer_client)
    create(other_client)


def test_deleted_case_number_cannot_be_reused(lawyer_client):
    body = create(lawyer_client)
    lawyer_client.delete(f"/api/cases/{body['id']}")
    assert lawyer_client.post("/api/cases", json=CASE).status_code == 409


def test_list_filters_and_search(lawyer_client):
    create(lawyer_client)
    create(lawyer_client, title="فصل تعسفي", internal_no="2026/002", case_type="labour", status="on_hold")
    create(lawyer_client, title="عقد إيجار", internal_no="2026/003", case_type="real_estate")
    assert len(lawyer_client.get("/api/cases").json()) == 3
    assert [c["internal_no"] for c in lawyer_client.get("/api/cases?q=002").json()] == ["2026/002"]
    assert [c["title"] for c in lawyer_client.get("/api/cases?q=إيجار").json()] == ["عقد إيجار"]
    assert [c["title"] for c in lawyer_client.get("/api/cases?case_type=labour").json()] == ["فصل تعسفي"]
    assert [c["title"] for c in lawyer_client.get("/api/cases?status=on_hold").json()] == ["فصل تعسفي"]
    assert lawyer_client.get("/api/cases?status=nope").status_code == 422
    assert len(lawyer_client.get("/api/cases?limit=1&offset=2").json()) == 1


def test_list_only_shows_own_office(lawyer_client, other_client):
    create(lawyer_client)
    create(other_client, title="قضية المكتب الآخر")
    assert [c["title"] for c in lawyer_client.get("/api/cases").json()] == ["نزاع ميراث"]


def test_patch_both_tables(lawyer_client, db_session):
    body = create(lawyer_client)
    url = f"/api/cases/{body['id']}"
    response = lawyer_client.patch(url, json={"title": "نزاع ميراث معدل", "claim_value": "25000"})
    assert response.status_code == 200
    assert response.json()["title"] == "نزاع ميراث معدل"
    assert response.json()["claim_value"] == "25000.00"
    assert response.json()["internal_no"] == "2026/001"

    updates = db_session.scalars(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(body["id"]), AuditLog.action == AuditAction.update)).all()
    assert {a.table_name: a.after for a in updates} == {
        "matters": {"title": "نزاع ميراث معدل"},
        "cases": {"claim_value": "25000.00"},
    }


def test_patch_validation(lawyer_client):
    first = create(lawyer_client)
    create(lawyer_client, internal_no="2026/002")
    url = f"/api/cases/{first['id']}"
    assert lawyer_client.patch(url, json={"internal_no": "2026/002"}).status_code == 409
    assert lawyer_client.patch(url, json={"internal_no": "2026/001"}).status_code == 200
    assert lawyer_client.patch(url, json={"title": None}).status_code == 422
    assert lawyer_client.patch(url, json={"closed_on": "2025-12-31"}).status_code == 422
    assert lawyer_client.patch(url, json={"case_type": None}).json()["case_type"] is None


def test_other_office_gets_404(lawyer_client, other_client):
    body = create(lawyer_client)
    url = f"/api/cases/{body['id']}"
    assert other_client.get(url).status_code == 404
    assert other_client.patch(url, json={"title": "x"}).status_code == 404
    assert other_client.delete(url).status_code == 404
    assert other_client.post(f"{url}/archive").status_code == 404
    assert lawyer_client.get(url).json()["title"] == "نزاع ميراث"


def test_soft_delete_keeps_both_rows(lawyer_client, db_session):
    body = create(lawyer_client)
    url = f"/api/cases/{body['id']}"
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(url).status_code == 404
    assert lawyer_client.get("/api/cases").json() == []
    case_id = uuid.UUID(body["id"])
    for model in (Matter, Case):
        row = db_session.get(model, case_id)
        db_session.refresh(row)
        assert row.deleted_at is not None
    deletes = db_session.scalars(select(AuditLog.table_name).where(
        AuditLog.record_id == case_id, AuditLog.action == AuditAction.delete)).all()
    assert sorted(deletes) == ["cases", "matters"]


def test_archive(lawyer_client, db_session):
    body = create(lawyer_client)
    url = f"/api/cases/{body['id']}"
    archived = lawyer_client.post(f"{url}/archive")
    assert archived.status_code == 200
    assert archived.json()["archived_at"] is not None

    assert lawyer_client.get("/api/cases").json() == []
    assert [c["id"] for c in lawyer_client.get("/api/cases?archived=true").json()] == [body["id"]]
    assert lawyer_client.get(url).status_code == 200

    again = lawyer_client.post(f"{url}/archive")
    assert again.json()["archived_at"] == archived.json()["archived_at"]
    archives = db_session.scalars(select(AuditLog).where(
        AuditLog.record_id == uuid.UUID(body["id"]), AuditLog.action == AuditAction.archive)).all()
    assert len(archives) == 1


def test_unknown_and_bad_ids(lawyer_client):
    assert lawyer_client.get(f"/api/cases/{uuid.uuid4()}").status_code == 404
    assert lawyer_client.get("/api/cases/not-a-uuid").status_code == 422


def test_list_by_client(lawyer_client):
    first = create_person(lawyer_client)
    second = create_person(lawyer_client, name="عميل ثان")
    a = create(lawyer_client, client_id=first["id"])
    create(lawyer_client, internal_no="B-1", client_id=second["id"])
    c = create(lawyer_client, internal_no="C-1")
    linked = lawyer_client.post(f"/api/matters/{c['id']}/clients",
                                json={"client_id": first["id"], "is_principal": False})
    assert linked.status_code == 201, linked.text
    found = lawyer_client.get(f"/api/cases?client_id={first['id']}").json()
    assert {item["id"] for item in found} == {a["id"], c["id"]}


def test_stage_filter_uses_the_current_stage(lawyer_client):
    first = create(lawyer_client, title="أ", internal_no="1")
    create(lawyer_client, title="بلا مرحلة", internal_no="2")
    for level, started in (("first_instance", "2026-01-01"), ("appeal", "2026-05-01")):
        response = lawyer_client.post(f"/api/cases/{first['id']}/stages", json={"level": level, "started_on": started})
        assert response.status_code == 201, response.text
    current = lawyer_client.get(f"/api/cases/{first['id']}").json()["current_stage"]["level"]
    found = {level: [c["title"] for c in lawyer_client.get(f"/api/cases?stage={level}").json()]
             for level in ("first_instance", "appeal", "cassation")}
    assert found == {level: ["أ"] if level == current else [] for level in found}
