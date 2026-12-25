"""Render the frontend in Node against the real app on the test database."""
import shutil
import socket
import subprocess
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
import uvicorn

from app.api.common import office_today
from tests.conftest import PASSWORD

SCRIPT = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "render_smoke.mjs"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def live_server():
    """Run the app with uvicorn in a background thread and give its base URL."""
    from app.main import app

    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"
    try:
        wait_until_up(base_url)
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def wait_until_up(base_url):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base_url}/api/health", trust_env=False).status_code == 200:
                return
        except httpx.TransportError:
            time.sleep(0.05)
    raise RuntimeError("The test server did not start")


def run_smoke(routes, email="admin@example.com"):
    """Render the routes as this user; fail with the script's output if any of them breaks.

    The calling test needs the `seed` fixture (or one built on it, such as `admin_client`).
    To test pages with data, create it through `admin_client` first, then call this.
    """
    with live_server() as base_url:
        result = subprocess.run(
            ["node", str(SCRIPT), "--base", base_url, "--email", email, "--password", PASSWORD,
             "--routes", ",".join(routes)],
            capture_output=True, text=True, timeout=120,
        )
    assert result.returncode == 0, f"render smoke test failed:\n{result.stdout}\n{result.stderr}"


def post(client, url, **body):
    response = client.post(url, json=body)
    assert response.status_code in (200, 201), f"{url}: {response.text}"
    return response.json()


def seed_data(client):
    """Data for the pages to show. Later parts add to it."""
    me = client.get("/api/auth/me").json()

    def day(n):
        return (office_today() + timedelta(days=n)).isoformat()

    def when(n):
        return (datetime.now(timezone.utc) + timedelta(days=n)).replace(microsecond=0).isoformat()

    person = post(client, "/api/clients", type="individual", name="أحمد محمد الخالدي", phone="0599123456",
                  email="ahmad@example.com")
    company = post(client, "/api/clients", type="company", name="شركة البناء الحديث", national_id="562012345")
    case = post(client, "/api/cases", title="نزاع ميراث – عائلة الخالدي", internal_no="C-1", client_id=person["id"],
                lawyer_id=me["id"], agreed_fee="4000", case_type="personal_status", filed_on=day(-30))
    stage = post(client, f"/api/cases/{case['id']}/stages", level="first_instance", court="nablus_first_instance",
                 case_no="412/2026")
    post(client, f"/api/stages/{stage['id']}/sessions", scheduled_at=when(2), notes="سماع الشهود")
    post(client, f"/api/matters/{case['id']}/tasks", text="تحضير قائمة الشهود", due_on=day(-1), assignee_id=me["id"])
    post(client, f"/api/matters/{case['id']}/required", text="سندات ملكية التركة", due_on=day(1))
    invoice = post(client, "/api/invoices", matter_id=case["id"],
                   lines=[{"description": "أتعاب", "kind": "fees", "amount": "1000"}])
    post(client, f"/api/invoices/{invoice['id']}/issue")
    post(client, "/api/receipts", client_id=person["id"], amount="400", allocations=[{"invoice_id": invoice["id"]}])
    execution = post(client, "/api/execs", internal_no="E-1", exec_no="331/2026", client_id=person["id"],
                     debtor_name="مصنع الريان للصناعات", value="5000")
    post(client, f"/api/execs/{execution['id']}/payments", amount="1000")
    office_file = post(client, "/api/office-files", title="تأسيس شركة البناء", internal_no="O-1", kind="company",
                       client_id=company["id"], agreed_fee="1500", company={"registration_no": "562012345"})
    files = {"file": ("وكالة.pdf", b"%PDF-1.4 smoke", "application/pdf")}
    response = client.post(f"/api/clients/{person['id']}/attachments", files=files)
    assert response.status_code == 201, response.text
    case_id, first = case["id"], stage["id"]
    lawyer = next(u for u in client.get("/api/users/directory").json() if u["role"] == "lawyer")
    post(client, f"/api/cases/{case_id}/opponents", name="ورثة محمود الخالدي", address="نابلس")
    post(client, f"/api/matters/{case_id}/lawyers", user_id=lawyer["id"], role="assistant")
    files = {"file": ("محضر.pdf", b"%PDF-1.4 minutes", "application/pdf")}
    response = client.post(f"/api/matters/{case_id}/attachments", files=files)
    assert response.status_code == 201, response.text
    minutes = response.json()
    post(client, f"/api/stages/{first}/sessions", scheduled_at=when(-5), status="held", decision="تأجيل لسماع البينات",
         minutes_attachment_id=minutes["id"], attending_lawyer_id=me["id"])
    judgment = post(client, f"/api/stages/{first}/judgments", kind="judgment", issued_on=day(-3), result="لصالح الموكل",
                    copy_attachment_id=minutes["id"])
    post(client, f"/api/matters/{case_id}/deadlines", kind="appeal", judgment_id=judgment["id"], starts_on=day(-3),
         duration_days=30, trigger_event="تبليغ الحكم")
    response = client.patch(f"/api/stages/{first}", json={"status": "ended", "ended_on": day(-2)})
    assert response.status_code == 200, response.text
    appeal = post(client, f"/api/cases/{case_id}/stages", level="appeal", court="court_of_appeal", case_no="87/2026",
                  previous_stage_id=first, started_on=day(-1))
    post(client, f"/api/stages/{appeal['id']}/sessions", scheduled_at=when(9))
    post(client, f"/api/matters/{case_id}/procedures", text="قيد الدعوى وتسجيلها", done_on=day(-30), stage_id=first)
    post(client, f"/api/matters/{case_id}/expenses", description="رسوم تبليغ", amount="40")
    post(client, f"/api/matters/{case_id}/fee-installments", amount="1000", due_on=day(-2))
    archived = post(client, "/api/cases", title="نزاع عمالي – فصل تعسفي", internal_no="C-2", status="closed")
    post(client, f"/api/cases/{archived['id']}/archive")
    return {"me": me, "person": person, "company": company, "case": case, "stage": stage, "invoice": invoice,
            "exec": execution, "office": office_file, "case2": archived}


def routes(ids):
    """The connected pages. Later parts add to this list."""
    person, company = ids["person"]["id"], ids["company"]["id"]
    case_id = ids["case"]["id"]
    tabs = ["stages", "sessions", "judgments", "deadlines", "procedures", "plan", "finance", "files", "history"]
    case_pages = ["#cases", f"#case-{case_id}", *[f"#case-{case_id}@{t}" for t in tabs],
                  f"#case-{ids['case2']['id']}", "#sessions"]
    return ["#dashboard", "#clients", f"#client-{person}", f"#client-{person}@invoices", f"#client-{person}@exec",
            f"#client-{person}@office", f"#client-{person}@files", f"#client-{company}", *case_pages]


def test_pages_render(admin_client):
    run_smoke(routes(seed_data(admin_client)))


def test_unknown_client_page(admin_client):
    run_smoke(["#client-00000000-0000-0000-0000-000000000000"])


def test_unknown_case_page(admin_client):
    run_smoke(["#case-00000000-0000-0000-0000-000000000000"])
