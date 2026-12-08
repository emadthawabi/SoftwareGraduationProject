import uuid

from sqlalchemy import select

from app.models.audit import AuditAction, AuditLog
from app.models.office import User
from app.models.shared import MatterClient
from tests.test_cases import CASE
from tests.test_cases import create as create_case
from tests.test_clients import create as create_client
from tests.test_stages import add as add_stage


def link(client, matter_id, client_id, principal=False):
    return client.post(f"/api/matters/{matter_id}/clients", json={"client_id": client_id, "is_principal": principal})


def add_lawyer(client, matter_id, user_id, role="assistant"):
    return client.post(f"/api/matters/{matter_id}/lawyers", json={"user_id": str(user_id), "role": role})


def test_people_need_login(anon, lawyer_client):
    case = create_case(lawyer_client)
    assert anon.get(f"/api/matters/{case['id']}/clients").status_code == 401
    assert anon.get(f"/api/matters/{case['id']}/lawyers").status_code == 401
    assert anon.get(f"/api/clients/{uuid.uuid4()}/matters").status_code == 401


def test_link_and_list_clients(lawyer_client, db_session):
    case = create_case(lawyer_client)
    first = create_client(lawyer_client, name="ب")
    second = create_client(lawyer_client, name="أ")
    response = link(lawyer_client, case["id"], first["id"], principal=True)
    assert response.status_code == 201
    assert response.json()["client_name"] == "ب" and response.json()["is_principal"] is True
    assert link(lawyer_client, case["id"], second["id"]).status_code == 201
    rows = lawyer_client.get(f"/api/matters/{case['id']}/clients").json()
    assert [(r["client_name"], r["is_principal"]) for r in rows] == [("ب", True), ("أ", False)]
    audit = db_session.scalar(select(AuditLog).where(
        AuditLog.table_name == "s_clients", AuditLog.action == AuditAction.create))
    assert audit is not None


def test_client_link_rules(lawyer_client, other_client):
    case = create_case(lawyer_client)
    person = create_client(lawyer_client)
    foreign = create_client(other_client)
    assert link(lawyer_client, case["id"], person["id"]).status_code == 201
    assert link(lawyer_client, case["id"], person["id"]).status_code == 409
    assert link(lawyer_client, case["id"], foreign["id"]).status_code == 422
    assert link(lawyer_client, case["id"], str(uuid.uuid4())).status_code == 422
    assert lawyer_client.post(f"/api/matters/{case['id']}/clients", json={}).status_code == 422


def test_only_one_principal_client(lawyer_client):
    case = create_case(lawyer_client)
    first, second = create_client(lawyer_client, name="أ"), create_client(lawyer_client, name="ب")
    link(lawyer_client, case["id"], first["id"], principal=True)
    assert link(lawyer_client, case["id"], second["id"], principal=True).status_code == 201
    principals = [r["client_name"] for r in lawyer_client.get(f"/api/matters/{case['id']}/clients").json()
                  if r["is_principal"]]
    assert principals == ["ب"]

    response = lawyer_client.post(f"/api/matters/{case['id']}/clients/{first['id']}/principal")
    assert response.status_code == 200 and response.json()["is_principal"] is True
    assert lawyer_client.get(f"/api/cases/{case['id']}").json()["principal_client"]["name"] == "أ"
    assert lawyer_client.post(f"/api/matters/{case['id']}/clients/{uuid.uuid4()}/principal").status_code == 404


def test_unlink_and_relink_client(lawyer_client, db_session):
    case = create_case(lawyer_client)
    person = create_client(lawyer_client)
    link(lawyer_client, case["id"], person["id"], principal=True)
    url = f"/api/matters/{case['id']}/clients/{person['id']}"
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(f"/api/matters/{case['id']}/clients").json() == []
    assert lawyer_client.get(f"/api/cases/{case['id']}").json()["principal_client"] is None
    assert lawyer_client.delete(url).status_code == 404

    again = link(lawyer_client, case["id"], person["id"])
    assert again.status_code == 201 and again.json()["is_principal"] is False
    rows = db_session.scalars(select(MatterClient).where(MatterClient.client_id == uuid.UUID(person["id"]))).all()
    assert len(rows) == 1


def test_linked_client_cannot_be_deleted(lawyer_client):
    case = create_case(lawyer_client)
    person = create_client(lawyer_client)
    link(lawyer_client, case["id"], person["id"])
    assert lawyer_client.delete(f"/api/clients/{person['id']}").status_code == 409
    lawyer_client.delete(f"/api/matters/{case['id']}/clients/{person['id']}")
    assert lawyer_client.delete(f"/api/clients/{person['id']}").status_code == 204


def test_client_of_deleted_case_can_be_deleted(lawyer_client):
    case = create_case(lawyer_client)
    person = create_client(lawyer_client)
    link(lawyer_client, case["id"], person["id"])
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.delete(f"/api/clients/{person['id']}").status_code == 204


def test_client_matters(lawyer_client, other_client):
    person = create_client(lawyer_client)
    first = create_case(lawyer_client)
    second = create_case(lawyer_client, internal_no="2026/002", title="قضية ثانية")
    create_case(lawyer_client, internal_no="2026/003")
    link(lawyer_client, first["id"], person["id"], principal=True)
    link(lawyer_client, second["id"], person["id"])
    rows = lawyer_client.get(f"/api/clients/{person['id']}/matters").json()
    assert {r["id"]: r["is_principal"] for r in rows} == {first["id"]: True, second["id"]: False}
    assert rows[0]["type"] == "case"
    assert other_client.get(f"/api/clients/{person['id']}/matters").status_code == 404


def test_link_and_list_lawyers(lawyer_client, seed):
    case = create_case(lawyer_client)
    response = add_lawyer(lawyer_client, case["id"], seed["lawyer"].id, "principal")
    assert response.status_code == 201
    assert response.json()["user_name"] == "lawyer" and response.json()["role"] == "principal"
    assert add_lawyer(lawyer_client, case["id"], seed["admin"].id).status_code == 201
    rows = lawyer_client.get(f"/api/matters/{case['id']}/lawyers").json()
    assert [(r["user_name"], r["role"]) for r in rows] == [("lawyer", "principal"), ("admin", "assistant")]
    assert lawyer_client.get(f"/api/cases/{case['id']}").json()["principal_lawyer"]["name"] == "lawyer"


def test_lawyer_link_rules(lawyer_client, db_session, seed):
    case = create_case(lawyer_client)
    assert add_lawyer(lawyer_client, case["id"], seed["lawyer"].id).status_code == 201
    assert add_lawyer(lawyer_client, case["id"], seed["lawyer"].id).status_code == 409
    assert add_lawyer(lawyer_client, case["id"], seed["other_admin"].id).status_code == 422
    assert add_lawyer(lawyer_client, case["id"], seed["admin"].id, "boss").status_code == 422
    user = db_session.get(User, seed["admin"].id)
    user.is_active = False
    db_session.commit()
    assert add_lawyer(lawyer_client, case["id"], seed["admin"].id).status_code == 422


def test_only_one_principal_lawyer(lawyer_client, seed):
    case = create_case(lawyer_client)
    add_lawyer(lawyer_client, case["id"], seed["lawyer"].id, "principal")
    add_lawyer(lawyer_client, case["id"], seed["admin"].id, "principal")
    roles = {r["user_name"]: r["role"] for r in lawyer_client.get(f"/api/matters/{case['id']}/lawyers").json()}
    assert roles == {"admin": "principal", "lawyer": "assistant"}

    url = f"/api/matters/{case['id']}/lawyers/{seed['lawyer'].id}"
    assert lawyer_client.patch(url, json={"role": "principal"}).json()["role"] == "principal"
    roles = {r["user_name"]: r["role"] for r in lawyer_client.get(f"/api/matters/{case['id']}/lawyers").json()}
    assert roles == {"admin": "assistant", "lawyer": "principal"}
    assert lawyer_client.patch(url, json={"role": "assistant"}).json()["role"] == "assistant"
    assert lawyer_client.get(f"/api/cases/{case['id']}").json()["principal_lawyer"] is None
    assert lawyer_client.patch(url, json={}).status_code == 422


def test_unlink_and_relink_lawyer(lawyer_client, seed):
    case = create_case(lawyer_client)
    add_lawyer(lawyer_client, case["id"], seed["lawyer"].id, "principal")
    url = f"/api/matters/{case['id']}/lawyers/{seed['lawyer'].id}"
    assert lawyer_client.delete(url).status_code == 204
    assert lawyer_client.get(f"/api/matters/{case['id']}/lawyers").json() == []
    assert lawyer_client.patch(url, json={"role": "assistant"}).status_code == 404
    assert add_lawyer(lawyer_client, case["id"], seed["lawyer"].id).json()["role"] == "assistant"


def test_create_case_with_client_and_lawyer(lawyer_client, seed):
    person = create_client(lawyer_client)
    response = lawyer_client.post("/api/cases", json={**CASE, "client_id": person["id"],
                                                      "lawyer_id": str(seed["lawyer"].id)})
    assert response.status_code == 201
    body = response.json()
    assert body["principal_client"] == {"id": person["id"], "name": "أحمد خالد"}
    assert body["principal_lawyer"] == {"id": str(seed["lawyer"].id), "name": "lawyer"}
    assert [r["is_principal"] for r in lawyer_client.get(f"/api/matters/{body['id']}/clients").json()] == [True]


def test_create_case_with_bad_client_saves_nothing(lawyer_client, other_client, seed):
    foreign = create_client(other_client)
    response = lawyer_client.post("/api/cases", json={**CASE, "client_id": foreign["id"]})
    assert response.status_code == 422
    bad_lawyer = lawyer_client.post("/api/cases", json={**CASE, "lawyer_id": str(seed["other_admin"].id)})
    assert bad_lawyer.status_code == 422
    assert lawyer_client.get("/api/cases").json() == []
    assert create_case(lawyer_client)["internal_no"] == CASE["internal_no"]


def test_case_list_lawyer_filter(lawyer_client, seed):
    mine = create_case(lawyer_client)
    theirs = create_case(lawyer_client, internal_no="2026/002")
    add_lawyer(lawyer_client, mine["id"], seed["lawyer"].id, "principal")
    add_lawyer(lawyer_client, theirs["id"], seed["admin"].id, "principal")
    ids = [c["id"] for c in lawyer_client.get(f"/api/cases?lawyer_id={seed['lawyer'].id}").json()]
    assert ids == [mine["id"]]


def test_case_search_covers_client_opponent_and_court_number(lawyer_client):
    by_client = create_case(lawyer_client, title="أ", internal_no="A-1")
    by_opponent = create_case(lawyer_client, title="ب", internal_no="A-2")
    by_court_no = create_case(lawyer_client, title="ج", internal_no="A-3")
    person = create_client(lawyer_client, name="سمر النابلسي")
    link(lawyer_client, by_client["id"], person["id"])
    lawyer_client.post(f"/api/cases/{by_opponent['id']}/opponents", json={"name": "مصنع الريان"})
    add_stage(lawyer_client, by_court_no["id"], case_no="412/2026")

    search = lambda q: [c["id"] for c in lawyer_client.get("/api/cases", params={"q": q}).json()]
    assert search("النابلسي") == [by_client["id"]]
    assert search("الريان") == [by_opponent["id"]]
    assert search("412/") == [by_court_no["id"]]
    lawyer_client.delete(f"/api/matters/{by_client['id']}/clients/{person['id']}")
    assert search("النابلسي") == []


def test_principals_in_case_list(lawyer_client, seed):
    case = create_case(lawyer_client)
    create_case(lawyer_client, internal_no="2026/002")
    person = create_client(lawyer_client)
    link(lawyer_client, case["id"], person["id"], principal=True)
    add_lawyer(lawyer_client, case["id"], seed["lawyer"].id, "principal")
    by_id = {c["id"]: c for c in lawyer_client.get("/api/cases").json()}
    assert by_id[case["id"]]["principal_client"]["name"] == "أحمد خالد"
    assert by_id[case["id"]]["principal_lawyer"]["name"] == "lawyer"
    assert [c["principal_client"] for c in by_id.values()].count(None) == 1


def test_other_office_gets_404(lawyer_client, other_client, seed):
    case = create_case(lawyer_client)
    person = create_client(lawyer_client)
    link(lawyer_client, case["id"], person["id"])
    add_lawyer(lawyer_client, case["id"], seed["lawyer"].id)
    base = f"/api/matters/{case['id']}"
    assert other_client.get(f"{base}/clients").status_code == 404
    assert other_client.get(f"{base}/lawyers").status_code == 404
    assert other_client.delete(f"{base}/clients/{person['id']}").status_code == 404
    assert other_client.patch(f"{base}/lawyers/{seed['lawyer'].id}", json={"role": "principal"}).status_code == 404
    assert add_lawyer(other_client, case["id"], seed["other_admin"].id).status_code == 404


def test_deleted_case_hides_people(lawyer_client, seed):
    case = create_case(lawyer_client)
    add_lawyer(lawyer_client, case["id"], seed["lawyer"].id)
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert lawyer_client.get(f"/api/matters/{case['id']}/lawyers").status_code == 404
