from tests.test_cases import create as create_case
from tests.test_clients import create as create_person
from tests.test_execs import create as create_exec
from tests.test_invoices import create as create_invoice
from tests.test_office_files import COMPANY, create as create_office_file


def search(client, q, **params):
    response = client.get("/api/search", params={"q": q, **params})
    assert response.status_code == 200, response.text
    return response.json()


def found(client, q, **params):
    return [(r["type"], r["id"]) for r in search(client, q, **params)]


def test_search_needs_login(anon):
    assert anon.get("/api/search?q=احمد").status_code == 401


def test_short_or_empty_query_finds_nothing(lawyer_client):
    create_person(lawyer_client)
    assert search(lawyer_client, "") == [] and search(lawyer_client, " أ ") == []
    assert search(lawyer_client, "%%") == []


def test_finds_every_kind_in_order(lawyer_client):
    person = create_person(lawyer_client, name="سامر الخطيب", national_id="401111111")
    case = create_case(lawyer_client, title="نزاع الخطيب على الأرض", client_id=person["id"])
    execution = create_exec(lawyer_client, client_id=person["id"], debtor_name="شركة الأفق")
    office = create_office_file(lawyer_client, COMPANY, client_id=person["id"])
    results = search(lawyer_client, "الخطيب")
    assert [(r["type"], r["id"]) for r in results] == [
        ("case", case["id"]), ("client", person["id"]), ("enforcement", execution["id"]), ("office", office["id"]),
    ]
    by_type = {r["type"]: r for r in results}
    assert by_type["case"]["subtitle"] == f"{case['internal_no']} · سامر الخطيب"
    assert by_type["case"]["status"] == "open" and by_type["case"]["archived"] is False
    assert by_type["client"]["subtitle"] == f"{person['phone']} · 401111111"
    assert by_type["enforcement"]["subtitle"] == f"{execution['exec_no']} · سامر الخطيب ضد شركة الأفق"
    assert by_type["office"]["kind"] == "company"
    assert found(lawyer_client, "562012345") == [("office", office["id"])]
    assert found(lawyer_client, "الأفق") == [("enforcement", execution["id"])]


def test_arabic_letters_and_marks_are_matched_loosely(lawyer_client):
    ahmad = create_person(lawyer_client, name="أحمد إبراهيم", national_id="401111111")
    muhammad = create_person(lawyer_client, name="مُحَمَّد علىّ", national_id="402222222")
    school = create_case(lawyer_client, title="قضية مدرسة النور", internal_no="S-1")
    assert found(lawyer_client, "احمد ابراهيم") == [("client", ahmad["id"])]
    assert found(lawyer_client, "إحمد") == [("client", ahmad["id"])]
    assert found(lawyer_client, "محمد علي") == [("client", muhammad["id"])]
    assert found(lawyer_client, "مدرسه") == [("case", school["id"])]
    assert found(lawyer_client, "مَدْرَسَة") == [("case", school["id"])]
    assert [c["id"] for c in lawyer_client.get("/api/clients?q=احمد").json()] == [ahmad["id"]]
    assert [c["id"] for c in lawyer_client.get("/api/cases?q=مدرسه").json()] == [school["id"]]


def test_per_type_limit_and_archived_last(lawyer_client):
    for n in range(7):
        create_person(lawyer_client, name=f"سامي {n}", national_id=f"40000000{n}")
    assert len(found(lawyer_client, "سامي")) == 5
    assert len(found(lawyer_client, "سامي", per_type=7)) == 7
    assert lawyer_client.get("/api/search?q=سامي&per_type=21").status_code == 422
    old = create_case(lawyer_client, title="ملف بيت قديم", internal_no="A-1")
    lawyer_client.post(f"/api/cases/{old['id']}/archive")
    new = create_case(lawyer_client, title="ملف بيت جديد", internal_no="A-2")
    results = search(lawyer_client, "ملف بيت")
    assert [r["id"] for r in results] == [new["id"], old["id"]] and results[1]["archived"] is True


def test_invoices_by_number(lawyer_client):
    person = create_person(lawyer_client)
    case = create_case(lawyer_client, client_id=person["id"])
    invoice = create_invoice(lawyer_client, case["id"], number="2026/0012")
    results = search(lawyer_client, "0012")
    assert [(r["type"], r["id"]) for r in results] == [("invoice", invoice["id"])]
    assert results[0]["status"] == "draft" and results[0]["subtitle"] == f"{person['name']} · {case['title']}"


def test_deleted_and_other_office_are_hidden(lawyer_client, other_client):
    gone = create_person(lawyer_client, name="محذوف تماما")
    lawyer_client.delete(f"/api/clients/{gone['id']}")
    case = create_case(lawyer_client, title="قضية محذوفة تماما", internal_no="D-1")
    lawyer_client.delete(f"/api/cases/{case['id']}")
    assert search(lawyer_client, "تماما") == []
    create_person(lawyer_client, name="عميل مكتبنا")
    assert search(other_client, "مكتبنا") == []
