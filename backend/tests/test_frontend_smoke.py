"""Render the frontend in Node against the real app on the test database."""
import json
import shutil
import socket
import subprocess
import tempfile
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

    A route is "#hash" or a dict with texts to check (see frontend/tests/README.md).

    The calling test needs the `seed` fixture (or one built on it, such as `admin_client`).
    To test pages with data, create it through `admin_client` first, then call this.
    """
    with tempfile.TemporaryDirectory() as folder, live_server() as base_url:
        routes_file = Path(folder) / "routes.json"
        routes_file.write_text(json.dumps(routes, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            ["node", str(SCRIPT), "--base", base_url, "--email", email, "--password", PASSWORD,
             "--routes-file", str(routes_file)],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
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
    exec_id, office_id = execution["id"], office_file["id"]
    post(client, f"/api/execs/{exec_id}/debtors", name="شركة الأفق للتجارة", address="نابلس")
    post(client, f"/api/matters/{exec_id}/procedures", text="تقديم طلب التنفيذ وفتح الملف", done_on=day(-20))
    post(client, f"/api/matters/{exec_id}/tasks", text="طلب بيع الأموال المحجوزة", kind="request", due_on=day(5))
    post(client, f"/api/matters/{exec_id}/lawyers", user_id=lawyer["id"], role="assistant")
    response = client.patch(f"/api/execs/{exec_id}", json={"original_case_id": case_id, "original_case_no": "412/2026"})
    assert response.status_code == 200, response.text
    files = {"file": ("سند قبض.pdf", b"%PDF-1.4 receipt", "application/pdf")}
    response = client.post(f"/api/matters/{exec_id}/attachments", files=files)
    assert response.status_code == 201, response.text
    post(client, f"/api/execs/{exec_id}/payments", amount="500", notes="الدفعة الثانية",
         receipt_attachment_id=response.json()["id"])
    post(client, f"/api/execs/{exec_id}/disbursements", amount="600", method="cash", handed_on=day(-1))
    exec2 = post(client, "/api/execs", internal_no="E-2", exec_no="31/2026", status="closed")
    post(client, f"/api/execs/{exec2['id']}/archive")
    files = {"file": ("مذكرة.pdf", b"%PDF-1.4 work", "application/pdf")}
    response = client.post(f"/api/matters/{office_id}/attachments", files=files)
    assert response.status_code == 201, response.text
    post(client, f"/api/matters/{office_id}/tasks", text="إعداد عقد التأسيس", status="done",
         attachment_id=response.json()["id"], assignee_id=me["id"])
    post(client, f"/api/matters/{office_id}/tasks", text="توقيع الشركاء", due_on=day(-1), assignee_id=lawyer["id"])
    post(client, f"/api/matters/{office_id}/tasks", text="إيداع رأس المال", kind="upcoming_procedure", due_on=day(3))
    post(client, f"/api/matters/{office_id}/required", text="سند إيداع رأس المال", due_on=day(4))
    post(client, f"/api/matters/{office_id}/procedures", text="حجز الاسم التجاري", done_on=day(-10))
    post(client, f"/api/matters/{office_id}/expenses", description="رسوم التسجيل", amount="450", kind="paid_fee")
    installment = post(client, f"/api/matters/{office_id}/fee-installments", amount="500", due_on=day(10))
    post(client, "/api/receipts", client_id=company["id"], amount="500",
         allocations=[{"fee_installment_id": installment["id"], "amount": "500"}])
    land = post(client, "/api/office-files", title="نقل ملكية أرض حوارة", internal_no="O-2", kind="land",
                client_id=person["id"], lawyer_id=lawyer["id"],
                land={"parcel_no": "45", "basin_no": "12", "area_name": "حوارة", "size": "1500",
                      "registry_office": "دائرة تسجيل أراضي نابلس"})
    post(client, "/api/office-files", title="استشارة حول عقد توريد", internal_no="O-3", status="closed")
    archived = post(client, "/api/cases", title="نزاع عمالي – فصل تعسفي", internal_no="C-2", status="closed")
    post(client, f"/api/cases/{archived['id']}/archive")
    ids = {"me": me, "person": person, "company": company, "case": case, "stage": stage, "invoice": invoice,
           "exec": execution, "office": office_file, "case2": archived,
           "exec2": exec2, "land": land}
    ids.update(seed_money(client, ids))
    return ids


def seed_money(client, ids):
    """Invoices in every state, receipts (one voided) and expenses on every kind of file."""
    def day(n):
        return (office_today() + timedelta(days=n)).isoformat()

    person, case_id = ids["person"]["id"], ids["case"]["id"]
    draft = post(client, "/api/invoices", matter_id=case_id, due_on=day(30), notes="مسودة للمراجعة",
                 lines=[{"description": "أتعاب الاستئناف", "kind": "fees", "amount": "1500"},
                        {"description": "رسوم المحكمة", "kind": "court_fees", "amount": "120.50"}])
    paid = post(client, "/api/invoices", matter_id=ids["exec"]["id"], client_id=person,
                lines=[{"description": "أتعاب التنفيذ", "kind": "fees", "amount": "300"}])
    post(client, f"/api/invoices/{paid['id']}/issue", issued_on=day(-10))
    cancelled = post(client, "/api/invoices", matter_id=case_id, lines=[{"description": "بند ملغى", "amount": "50"}])
    post(client, f"/api/invoices/{cancelled['id']}/issue")
    post(client, f"/api/invoices/{cancelled['id']}/cancel")
    transfer = post(client, "/api/receipts", client_id=person, amount="300", method="transfer", reference="TR-77",
                    allocations=[{"invoice_id": paid["id"]}])
    response = client.post(f"/api/clients/{person}/attachments",
                           files={"file": ("سند قبض.pdf", b"%PDF-1.4 receipt", "application/pdf")})
    assert response.status_code == 201, response.text
    installment = client.get(f"/api/matters/{case_id}/fee-installments").json()[0]
    cheque = post(client, "/api/receipts", client_id=person, amount="700", method="cheque", reference="CH-1001",
                  receipt_attachment_id=response.json()["id"],
                  allocations=[{"fee_installment_id": installment["id"], "amount": "250"}])
    voided = post(client, "/api/receipts", client_id=person, amount="100",
                  allocations=[{"invoice_id": ids["invoice"]["id"], "amount": "100"}])
    post(client, f"/api/receipts/{voided['id']}/void", reason="أُدخل مرتين")
    category = post(client, "/api/lists", kind="expense_category", name="إيجار")
    response = client.post("/api/attachments", files={"file": ("إيصال الإيجار.pdf", b"%PDF-1.4 voucher", "application/pdf")})
    assert response.status_code == 201, response.text
    post(client, "/api/expenses", description="إيجار المكتب", amount="1200", category_id=category["id"],
         voucher_attachment_id=response.json()["id"])
    post(client, "/api/expenses", description="رسوم طلب تنفيذ", amount="35", kind="paid_fee", matter_id=ids["exec"]["id"])
    post(client, "/api/expenses", description="رسوم تسجيل شركة", amount="450", kind="paid_fee", matter_id=ids["office"]["id"])
    return {"draft": draft, "paid": paid, "cancelled": cancelled, "transfer": transfer, "cheque": cheque, "voided": voided}


def seed_admin_data(client):
    """Data for the admin pages: users in each state, list items, office details (all leave audit rows)."""
    post(client, "/api/users", name="سكرتيرة المكتب", email="secretary@example.com", role="secretary",
         temporary_password="Temporary-123")
    former = post(client, "/api/users", name="محامٍ سابق", email="former@example.com", role="lawyer",
                  temporary_password="Temporary-123")
    post(client, f"/api/users/{former['id']}/deactivate")
    post(client, "/api/lists", kind="expense_category", name="رسوم بريد")
    post(client, "/api/lists", kind="attachment_category", name="لوائح الدعوى")
    response = client.patch("/api/office", json={"phone": "092345678", "address": "نابلس – شارع فيصل"})
    assert response.status_code == 200, response.text


# what each admin page must show to an admin, and must never show to anyone else
ADMIN_PAGES = {
    "#users": ["سكرتيرة المكتب", "secretary@example.com", "موقوف", "بانتظار تغيير كلمة المرور"],
    "#settings": ["مكتب الاختبار", "092345678", "نابلس – شارع فيصل"],
    "#audit": ["دخول ناجح", "المستخدمون", "التالي"],
    "#lists": ["رسوم بريد", "لوائح الدعوى"],
}


def admin_routes():
    return [{"route": r, "expect": texts, "absent": ["غير مسموح"], "nav_expect": ["الإدارة"]}
            for r, texts in ADMIN_PAGES.items()]


def money_routes(ids):
    """Invoices in each state (partial, draft, paid, cancelled), receipts (allocated, partly allocated, voided)."""
    invoices = [ids[k]["id"] for k in ("invoice", "draft", "paid", "cancelled")]
    receipts = [ids[k]["id"] for k in ("transfer", "cheque", "voided")]
    person, company = ids["person"]["id"], ids["company"]["id"]
    return ["#invoices", *[f"#invoice-{i}" for i in invoices], "#receipts", *[f"#receipt-{r}" for r in receipts],
            "#expenses", "#expenses@matters", f"#client-{person}@receipts", f"#client-{company}@receipts"]


def routes(ids):
    """The connected pages. Later parts add to this list."""
    person, company = ids["person"]["id"], ids["company"]["id"]
    case_id = ids["case"]["id"]
    tabs = ["stages", "sessions", "judgments", "deadlines", "procedures", "plan", "finance", "files", "history"]
    case_pages = ["#cases", f"#case-{case_id}", *[f"#case-{case_id}@{t}" for t in tabs],
                  f"#case-{ids['case2']['id']}", "#sessions"]
    exec_id, office_id, land_id = ids["exec"]["id"], ids["office"]["id"], ids["land"]["id"]
    exec_tabs = ["procedures", "payments", "handovers", "parties", "files", "history"]
    office_tabs = ["overview", "tasks", "procedures", "papers", "fees", "files", "history"]
    exec_pages = ["#exec", f"#exec-{exec_id}", *[f"#exec-{exec_id}@{t}" for t in exec_tabs],
                  f"#exec-{ids['exec2']['id']}"]
    office_pages = ["#office", *[f"#office-{f}" for f in (office_id, land_id)],
                    *[f"#office-{f}@{t}" for f in (office_id, land_id) for t in office_tabs]]
    return ["#dashboard", "#clients", f"#client-{person}", f"#client-{person}@invoices", f"#client-{person}@exec",
            f"#client-{person}@office", f"#client-{person}@files", f"#client-{company}", *case_pages,
            *exec_pages, *office_pages, *money_routes(ids)]


def test_pages_render(admin_client):
    ids = seed_data(admin_client)
    seed_admin_data(admin_client)
    run_smoke([*routes(ids), *admin_routes()])


def test_pages_render_as_lawyer(admin_client):
    ids = seed_data(admin_client)
    seed_admin_data(admin_client)
    pages = [{"route": r, "absent": ["غير مسموح"], "nav_absent": ["الإدارة"]} for r in routes(ids)]
    forbidden = [{"route": r, "expect": ["غير مسموح"], "absent": texts, "nav_absent": ["الإدارة"]}
                 for r, texts in ADMIN_PAGES.items()]
    run_smoke(pages + forbidden, email="lawyer@example.com")


def test_unknown_route_shows_the_dashboard(admin_client):
    run_smoke([{"route": "#no-such-page", "expect": ["لوحة التحكم"]}])


def test_unknown_client_page(admin_client):
    run_smoke(["#client-00000000-0000-0000-0000-000000000000"])


def test_unknown_case_page(admin_client):
    run_smoke(["#case-00000000-0000-0000-0000-000000000000"])


def test_unknown_exec_page(admin_client):
    run_smoke(["#exec-00000000-0000-0000-0000-000000000000"])


def test_unknown_office_page(admin_client):
    run_smoke(["#office-00000000-0000-0000-0000-000000000000"])


def test_unknown_money_pages(admin_client):
    run_smoke(["#invoice-00000000-0000-0000-0000-000000000000", "#receipt-00000000-0000-0000-0000-000000000000",
               "#invoice-not-a-uuid"])


def test_history_shows_arabic_field_names(admin_client):
    case = post(admin_client, "/api/cases", title="قضية السجل", internal_no="H-1", agreed_fee="4000")
    response = admin_client.patch(f"/api/cases/{case['id']}", json={"agreed_fee": "5000", "status": "on_hold"})
    assert response.status_code == 200, response.text
    run_smoke([{"route": f"#case-{case['id']}@history", "expect": ["الأتعاب المتفق عليها", "معلقة"],
                "absent": ["agreed_fee", "on_hold"]}])
