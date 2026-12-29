"""The demo seeder (python -m app.cli seed-demo), run on the test database."""
import shutil

import pytest

from app import cli
from app.demo_seed import seed_demo
from tests.conftest import login, new_client
from tests.test_frontend_smoke import run_smoke


def rows(client, url, **params):
    response = client.get(url, params={"limit": 200, **params})
    assert response.status_code == 200, response.text
    return response.json()


def get(client, url):
    response = client.get(url)
    assert response.status_code == 200, response.text
    return response.json()


def client_for(email):
    client = new_client()
    assert login(client, email).status_code == 200
    return client


def test_seed_demo_fills_one_office_once(seed):
    summary = seed_demo("admin@example.com", yes=True)
    assert summary.startswith("Demo data added"), summary
    assert new_client().get("/api/cases").status_code == 401  # the override is gone

    admin = client_for("admin@example.com")
    cases = [c for c in rows(admin, "/api/cases") if c["internal_no"].startswith("D-C-")]
    assert len(cases) >= 25
    assert len(rows(admin, "/api/cases", archived=True)) == 2
    assert len(rows(admin, "/api/clients")) == 25
    execs, files = rows(admin, "/api/execs"), rows(admin, "/api/office-files")
    assert (len(execs), len(files)) == (10, 10)
    invoices = rows(admin, "/api/invoices")
    assert len(invoices) == 20
    assert {i["status"] for i in invoices} == {"draft", "issued", "cancelled"}
    assert {i["payment_status"] for i in invoices if i["status"] == "issued"} == {"unpaid", "partial", "paid"}
    receipts = rows(admin, "/api/receipts")
    assert len(receipts) >= 14 and any(r["entry_status"] == "voided" for r in receipts)
    assert len(rows(admin, "/api/receipts", unallocated=True)) == 1
    assert len(rows(admin, "/api/expenses", scope="office")) >= 30

    cards = get(admin, "/api/dashboard")["cards"]
    assert all(float(cards[k]) > 0 for k in ("open_cases", "clients", "sessions_next_7_days", "overdue_tasks",
                                            "fees_due", "exec_not_handed_over")), cards
    assert all(float(v) > 0 for v in get(admin, "/api/invoices/summary").values())
    assert all(v > 0 for v in get(admin, "/api/nav-counts").values())

    other = client_for("other@example.com")
    for url in ("/api/cases", "/api/clients", "/api/execs", "/api/office-files", "/api/invoices", "/api/expenses"):
        assert rows(other, url) == []
    assert len(rows(other, "/api/users")) == 1

    again = seed_demo("admin@example.com", yes=True)
    assert again.startswith("Nothing added"), again
    assert len(rows(admin, "/api/clients")) == 25 and len(rows(admin, "/api/invoices")) == 20

    if shutil.which("node"):
        run_smoke(["#dashboard", "#cases", f"#case-{cases[0]['id']}@finance", f"#exec-{execs[0]['id']}",
                   f"#office-{files[0]['id']}", "#invoices", "#receipts"])


@pytest.mark.parametrize("email", ["lawyer@example.com", "nobody@example.com"])
def test_seed_demo_refuses_without_a_clear_office(seed, email):
    assert seed_demo(email, yes=True).startswith("Nothing added")
    assert rows(client_for("admin@example.com"), "/api/clients") == []


@pytest.mark.parametrize("typed", ["", "مكتب آخر"])
def test_seed_demo_asks_for_the_office_name(seed, monkeypatch, typed):
    monkeypatch.setattr("builtins.input", lambda _prompt: typed)
    assert seed_demo("admin@example.com").startswith("Nothing added")
    assert rows(client_for("admin@example.com"), "/api/clients") == []


def test_seed_demo_needs_an_email(monkeypatch):
    monkeypatch.setattr("sys.argv", ["cli", "seed-demo"])
    with pytest.raises(SystemExit):
        cli.main()


def test_seed_demo_refuses_an_office_with_files(seed):
    admin = client_for("admin@example.com")
    client = admin.post("/api/clients", json={"name": "موكل", "type": "individual"})
    assert client.status_code == 201, client.text
    case = admin.post("/api/cases", json={"title": "دعوى", "case_type": "labour", "internal_no": "1",
                                          "client_id": client.json()["id"]})
    assert case.status_code == 201, case.text
    assert seed_demo("admin@example.com", yes=True).startswith("Nothing added. This office already has files")
