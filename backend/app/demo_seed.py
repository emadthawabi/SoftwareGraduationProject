"""Fill one office with Arabic sample data, for demos: python -m app.cli seed-demo

Everything goes through the real API (in this process, no server needed), so the checks, totals,
database rules and audit rows are the same as when a person types the data in. It only adds rows.
"""
import random
import secrets
import struct
import uuid
import zlib
from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.common import office_today
from app.core.config import settings
from app.core.security import AuthContext, get_auth
from app.db.session import SessionLocal
from app.main import app
from app.models.matter import Matter
from app.models.office import Office, User, UserRole
from app.services.default_lists import add_default_lists

# Every demo file number starts with this, which is also how a second run is noticed.
PREFIX = "D-"

LAWYERS = ("المحامية رنا الشكعة", "المحامي محمود عودة", "المحامي يزن التميمي")

PEOPLE = (
    "خالد يوسف النابلسي", "سمر إبراهيم الحاج", "محمد عبد الرحمن قاسم", "هبة وليد الطويل", "عمر فؤاد الجعبري",
    "ليلى سامي حنون", "أيمن نصر الدين عواد", "رولا جمال البرغوثي", "فادي حسن دويكات", "نادية عصام المصري",
    "طارق زياد أبو بكر", "إيمان خليل الرجبي", "باسم عدنان صوافطة", "دعاء ماهر الأشقر", "سليم راتب القواسمي",
    "منى توفيق عبد الهادي", "جهاد كمال السعدي", "وفاء نبيل الخطيب", "رائد مصطفى زكارنة",
)
COMPANIES = (
    "شركة جبل النار للمقاولات", "شركة الزيتونة للتجارة العامة", "مصنع الخليل للأحذية",
    "شركة رام الله للنقل والتخليص", "مؤسسة جنين الزراعية", "شركة سنابل للمواد الغذائية",
)
CITIES = ("نابلس – شارع فيصل", "نابلس – رفيديا", "رام الله – الإرسال", "جنين – شارع أبو بكر",
          "الخليل – عين سارة", "طولكرم – وسط البلد", "قلقيلية", "طوباس")
OPPONENTS = (
    "ورثة أحمد صالح العموري", "شركة النور للإسكان", "يوسف محمود الشلبي", "بلدية نابلس", "مؤسسة الأمل التجارية",
    "سعيد عبد الله مرعي", "شركة القدس للتأمين", "حنان فارس عطية", "مصنع الشرق للبلاستيك", "جمال رشيد بشارات",
)
CASE_TITLES = {
    "personal_status": ("حصر إرث وتقسيم تركة", "دعوى نفقة", "إثبات نسب", "دعوى حضانة", "مطالبة بمهر مؤجل"),
    "real_estate": ("منع معارضة في عقار", "إزالة شيوع في أرض", "فسخ عقد بيع شقة", "إخلاء مأجور", "تثبيت ملكية"),
    "labour": ("مطالبة بحقوق عمالية", "فصل تعسفي", "مكافأة نهاية خدمة", "تعويض إصابة عمل", "أجور متأخرة"),
    "commercial": ("مطالبة بقيمة شيكات", "فض شراكة تجارية", "إخلال بعقد توريد", "مطالبة بثمن بضاعة",
                   "تعويض عن تأخير تنفيذ"),
}
FIRST_COURT = {"labour": "labour_court", "commercial": "nablus_commercial"}
LEVELS = ("first_instance", "appeal", "cassation")
SESSION_NOTES = ("سماع شهود الجهة المدعية", "تقديم البينات الخطية", "مناقشة تقرير الخبير", "المرافعة الختامية",
                 "تبليغ المدعى عليه", "تقديم لائحة جوابية")
DECISIONS = ("قررت المحكمة سماع باقي الشهود", "قررت المحكمة تعيين خبير", "تم إبراز البينات وضمها للملف",
             "أُمهل الخصم لتقديم دفوعه")
POSTPONE_REASONS = ("تغيّب وكيل الخصم", "عدم تبليغ الشاهد", "انتداب القاضي", "طلب مهلة لتقديم مستند")
WORK_TASKS = ("تحضير مذكرة دفاع", "مراجعة قلم المحكمة", "تجهيز قائمة الشهود", "الاتصال بالموكل لاستكمال الأوراق",
              "صياغة اللائحة الجوابية", "دراسة تقرير الخبير", "استخراج صورة عن الحكم")
PROCEDURES = ("قيد الدعوى ودفع الرسم", "تبليغ الخصم بلائحة الدعوى", "إيداع قائمة البينات",
              "تقديم طلب تعيين خبير", "متابعة التبليغات لدى القلم", "اجتماع مع الموكل في المكتب")
PAPERS = ("صورة هوية الموكل", "وكالة خاصة مصدقة", "إخراج قيد حديث", "عقد البيع الأصلي", "كشف حساب بنكي",
          "حجة حصر الإرث", "شهادة تسجيل الشركة")


class SeedError(RuntimeError):
    pass


class Demo:
    """The API client plus what every step needs: today, a fixed random source and a counter."""

    def __init__(self, client: TestClient, auth: AuthContext):
        self.client = client
        self.auth = auth
        self.rng = random.Random(2026)  # same choices on every run
        self.today = office_today()
        self.counts: Counter = Counter()

    def day(self, offset: int) -> str:
        return (self.today + timedelta(days=offset)).isoformat()

    def money(self, low: int, high: int, step: int = 50) -> int:
        return self.rng.randrange(low, high + step, step)

    # ----- calls: every answer is checked -----

    def call(self, method: str, url: str, **kwargs) -> Any:
        response = self.client.request(method, url, **kwargs)
        if response.status_code not in (200, 201):
            raise SeedError(f"{method} {url} failed with {response.status_code}: {response.text}\n"
                            f"Request body: {kwargs.get('json')}")
        return response.json()

    def get(self, url: str, **params) -> Any:
        return self.call("GET", url, params=params)

    def post(self, url: str, count: str | None = None, **body) -> Any:
        result = self.call("POST", url, json=body)
        if count:
            self.counts[count] += 1
        return result

    def patch(self, url: str, **body) -> Any:
        return self.call("PATCH", url, json=body)

    def upload(self, url: str, name: str, content: bytes, **fields) -> dict:
        mime = "image/png" if name.endswith(".png") else "application/pdf"
        result = self.call("POST", url, files={"file": (name, content, mime)}, data=fields)
        self.counts["attachments"] += 1
        return result


# ----- small files made from bytes -----

def tiny_pdf(label: str) -> bytes:
    """A valid one-page PDF that shows one line of Latin text (Arabic would need an embedded font)."""
    text = f"BT /F1 14 Tf 40 780 Td (Demo document {label}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(text), text),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf, offsets = b"%PDF-1.4\n%demo\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return pdf + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)


def tiny_png(size: int = 64) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + b"\x2e\x5c\x8a" * size for _ in range(size))
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


# ----- users, lists, clients -----

def seed_lawyers(demo: Demo) -> list[str]:
    """Three lawyers. Their passwords are random and thrown away: the admin resets them in the UI."""
    mine = {user["email"]: user["id"] for user in demo.get("/api/users", limit=200)}
    ids = []
    for number, name in enumerate(LAWYERS, 1):
        email = f"demo.lawyer{number}@example.com"
        with SessionLocal() as db:  # emails are unique across all offices
            if email not in mine and db.scalar(select(User.id).where(User.email == email)) is not None:
                email = f"demo.lawyer{number}.{demo.auth.office_id.hex[:6]}@example.com"
        if email in mine:  # left over from a run that stopped half way
            ids.append(mine[email])
            continue
        user = demo.post("/api/users", "lawyers", name=name, email=email, role="lawyer",
                         phone=f"0598{100000 + number}", temporary_password=secrets.token_urlsafe(24))
        ids.append(user["id"])
    return ids


def seed_categories(demo: Demo) -> tuple[dict[str, str], list[str]]:
    """Add the missing default categories (same code as seed-lists) and return their ids."""
    with SessionLocal(info={"office_id": demo.auth.office_id}) as db:
        add_default_lists(db, demo.auth.office_id, demo.auth.user_id)
        db.commit()
    expense = {item["name"]: item["id"] for item in demo.get("/api/lists", kind="expense_category")}
    attachment = [item["id"] for item in demo.get("/api/lists", kind="attachment_category")]
    return expense, attachment


def seed_clients(demo: Demo) -> list[dict]:
    clients = []
    for number, name in enumerate(PEOPLE + COMPANIES):
        is_company = name in COMPANIES
        body = {"type": "company" if is_company else "individual", "name": name,
                "phone": f"059{demo.rng.randrange(1000000, 9999999)}", "address": demo.rng.choice(CITIES),
                "national_id": str(demo.rng.randrange(562000000, 562999999) if is_company
                                   else demo.rng.randrange(400000000, 999999999))}
        if is_company or number % 3 == 0:
            body["email"] = f"client{number + 1}@example.com"
        clients.append(demo.post("/api/clients", "clients", **body))
    return clients


# ----- cases -----

def session_time(demo: Demo, offset: int) -> str:
    """A morning hour on a court day (courts do not sit on Friday or Saturday)."""
    day: date = demo.today + timedelta(days=offset)
    while day.weekday() in (4, 5):
        day += timedelta(days=1 if offset > 0 else -1)
    clock = time(demo.rng.choice((9, 10, 11, 12)), demo.rng.choice((0, 30)))
    return datetime.combine(day, clock, ZoneInfo(settings.office_timezone)).isoformat()


def seed_cases(demo: Demo, clients: list[dict], lawyers: list[str]) -> list[dict]:
    cases = []
    for number in range(30):
        kind = list(CASE_TITLES)[number % 4]
        client = clients[number % len(clients)]
        lawyer = lawyers[number % len(lawyers)]
        age = demo.rng.randrange(40, 181)
        status = "closed" if number in (5, 11, 17, 23, 26, 29) else "on_hold" if number in (7, 14, 21) else "open"
        body = {"title": f"{demo.rng.choice(CASE_TITLES[kind])} – {client['name']}",
                "internal_no": f"D-C-{number + 1:03d}", "case_type": kind, "status": status,
                "client_id": client["id"], "lawyer_id": lawyer, "opened_on": demo.day(-age),
                "filed_on": demo.day(-age + 3), "agreed_fee": str(demo.money(1500, 9000, 300)),
                "claim_value": str(demo.money(5000, 90000, 500)), "fees_payer": "client"}
        if status == "closed":
            body.update(closed_on=demo.day(-demo.rng.randrange(1, 20)), close_reason="صدور حكم نهائي")
        case = demo.post("/api/cases", "cases", **body)
        case.update(age=age, client=client, lawyer=lawyer)
        cases.append(case)

        for name in demo.rng.sample(OPPONENTS, 1 + number % 2):
            demo.post(f"/api/cases/{case['id']}/opponents", "opponents", name=name, address=demo.rng.choice(CITIES))
        seed_stages(demo, case, number)
        seed_case_work(demo, case, number, lawyers)
    # the last two closed cases go to the archive
    for case in (cases[26], cases[29]):
        demo.post(f"/api/cases/{case['id']}/archive")
    return cases


def seed_stages(demo: Demo, case: dict, number: int) -> None:
    """1 to 3 stages, one after the other, each with its sessions and (when ended) its judgment."""
    stage_count = 3 if number % 9 == 8 else 2 if number % 4 == 1 else 1
    length = case["age"] // stage_count
    closed = case["status"] == "closed"
    previous = None
    for index in range(stage_count):
        start = -case["age"] + index * length
        last = index == stage_count - 1
        ended = closed or not last
        end = start + length - 1 if not last else -demo.rng.randrange(1, 10) if closed else -1
        court = (FIRST_COURT.get(case["case_type"], "nablus_first_instance") if index == 0
                 else "court_of_appeal" if index == 1 else None)
        body = {"level": LEVELS[index], "court": court, "case_no": f"{100 + number * 7 + index}/2026",
                "started_on": demo.day(start), "status": "ended" if ended else "ongoing",
                "previous_stage_id": previous}
        if ended:
            body["ended_on"] = demo.day(end)
        stage = demo.post(f"/api/cases/{case['id']}/stages", "stages", **body)
        previous = stage["id"]
        seed_past_sessions(demo, case, stage, start, end)
        if ended:
            judgment = demo.post(f"/api/stages/{stage['id']}/judgments", "judgments", kind="judgment",
                                 issued_on=demo.day(end), notified_on=demo.day(min(end + 2, 0)),
                                 result=demo.rng.choice(("الحكم لصالح الموكل", "رد الدعوى جزئياً",
                                                         "إلزام الخصم بالمبلغ المدعى به")))
            case["judgment"] = judgment
        elif number % 6 == 2:
            demo.post(f"/api/stages/{stage['id']}/judgments", "judgments", kind="decision",
                      issued_on=demo.day(-demo.rng.randrange(2, 20)), result="قرار بتعيين خبير")
    if case["status"] == "open":
        seed_upcoming_sessions(demo, case, previous, number)


def seed_past_sessions(demo: Demo, case: dict, stage: dict, start: int, end: int) -> None:
    offsets = sorted(demo.rng.sample(range(start + 1, end), min(demo.rng.choice((1, 2, 2)), end - start - 1)))
    for offset in offsets:
        body = {"scheduled_at": session_time(demo, offset), "attending_lawyer_id": case["lawyer"],
                "notes": demo.rng.choice(SESSION_NOTES)}
        if demo.rng.random() < 0.3:
            body.update(status="postponed", postponement_reason=demo.rng.choice(POSTPONE_REASONS))
        else:
            body.update(status="held", decision=demo.rng.choice(DECISIONS))
        demo.post(f"/api/stages/{stage['id']}/sessions", "past_sessions", **body)


def seed_upcoming_sessions(demo: Demo, case: dict, stage_id: str, number: int) -> None:
    offsets = []
    if number % 4 == 0:
        offsets = [demo.rng.randrange(1, 6)]  # this week
    elif number % 4 in (1, 2):
        offsets = [demo.rng.randrange(8, 24)]
    if number % 8 in (0, 1):
        offsets.append(demo.rng.randrange(26, 43))
    for offset in offsets:
        demo.post(f"/api/stages/{stage_id}/sessions", "upcoming_sessions", scheduled_at=session_time(demo, offset),
                  attending_lawyer_id=case["lawyer"], notes=demo.rng.choice(SESSION_NOTES))


def seed_case_work(demo: Demo, case: dict, number: int, lawyers: list[str]) -> None:
    """Procedures, tasks, required papers, legal deadlines and expenses of one case."""
    matter = f"/api/matters/{case['id']}"
    for text in demo.rng.sample(PROCEDURES, 1 + number % 3):
        demo.post(f"{matter}/procedures", "procedures", text=text,
                  done_on=demo.day(-demo.rng.randrange(1, case["age"])))
    if case["status"] != "closed":
        seed_tasks(demo, case["id"], number, [case["lawyer"], demo.rng.choice(lawyers)], WORK_TASKS)
        seed_papers(demo, case["id"], number)
    if number % 5 == 0 and case["status"] == "open":
        seed_deadline(demo, case, number // 5)
    if number % 2 == 0:
        demo.post(f"{matter}/expenses", "file_expenses", description="رسوم قيد وتبليغ", kind="paid_fee",
                  amount=str(demo.money(40, 300, 10)), spent_on=demo.day(-demo.rng.randrange(1, case["age"])))
    if number % 3 == 0:
        demo.post(f"{matter}/expenses", "file_expenses", description="مواصلات وتصوير مستندات",
                  amount=str(demo.money(20, 120, 5)), spent_on=demo.day(-demo.rng.randrange(1, case["age"])))


def seed_tasks(demo: Demo, matter_id: str, number: int, lawyers: list[str], texts: tuple[str, ...]) -> None:
    """One or two tasks: in turn overdue, done, and still to come."""
    for index, text in enumerate(demo.rng.sample(texts, 1 + number % 2)):
        body = {"text": text, "assignee_id": lawyers[index % len(lawyers)]}
        state = (number + index) % 3
        if state == 0:
            body["due_on"] = demo.day(-demo.rng.randrange(1, 15))
        elif state == 1:
            done = -demo.rng.randrange(1, 30)
            body.update(due_on=demo.day(done + 2), status="done", done_on=demo.day(done))
        else:
            body["due_on"] = demo.day(demo.rng.randrange(1, 30))
        demo.post(f"/api/matters/{matter_id}/tasks", "tasks", **body)


def seed_papers(demo: Demo, matter_id: str, number: int) -> None:
    for index, text in enumerate(demo.rng.sample(PAPERS, 1 + number % 2)):
        body = {"text": text, "due_on": demo.day(demo.rng.randrange(2, 30))}
        if (number + index) % 3 == 0:
            body.update(status="received", received_on=demo.day(-demo.rng.randrange(1, 30)))
        demo.post(f"/api/matters/{matter_id}/required", "required_items", **body)


def seed_deadline(demo: Demo, case: dict, index: int) -> None:
    """Every other one is due within a week; the first of the rest is verified."""
    soon = index % 2 == 0
    start = -demo.rng.randrange(25, 28) if soon else -demo.rng.randrange(2, 12)
    judgment = case.get("judgment")
    body = {"kind": "appeal" if judgment else "other", "starts_on": demo.day(start), "duration_days": 30,
            "trigger_event": "استئناف الحكم خلال المدة القانونية" if judgment else "تقديم اللائحة الجوابية",
            "judgment_id": judgment["id"] if judgment else None}
    deadline = demo.post(f"/api/matters/{case['id']}/deadlines", "deadlines", **body)
    if index == 1:
        demo.post(f"/api/deadlines/{deadline['id']}/verify", approved_on=deadline["calculated_on"])


# ----- enforcement files -----

def seed_execs(demo: Demo, clients: list[dict], lawyers: list[str], cases: list[dict]) -> list[dict]:
    closed_cases = [case for case in cases if case["status"] == "closed"]
    debtors = ("مصنع الريان للصناعات", "عماد صبحي الكيلاني", "شركة الأفق للتجارة", "نضال فتحي جرار",
               "مؤسسة البيان", "وسيم عارف حمدان", "شركة المنارة للأثاث", "أشرف زهير دغلس",
               "محلات الوفاء التجارية", "رامي شحادة أبو غوش")
    execs = []
    for number, debtor in enumerate(debtors):
        client = clients[(number * 3) % len(clients)]
        lawyer = lawyers[number % len(lawyers)]
        value = demo.money(4000, 40000, 500)
        body = {"internal_no": f"D-E-{number + 1:02d}", "exec_no": f"{210 + number * 13}/2026",
                "client_id": client["id"], "lawyer_id": lawyer, "debtor_name": debtor, "value": str(value),
                "opened_on": demo.day(-demo.rng.randrange(100, 180)), "agreed_fee": str(demo.money(500, 3000, 100)),
                "bond": demo.rng.choice(("شيك مرتجع", "كمبيالة مستحقة", "حكم محكمة قطعي", "سند دين منظم"))}
        if number < 3:
            body.update(original_case_id=closed_cases[number]["id"], original_case_no=f"{300 + number}/2025")
        execution = demo.post("/api/execs", "execs", **body)
        execution.update(client=client, lawyer=lawyer)
        execs.append(execution)

        matter = f"/api/matters/{execution['id']}"
        demo.post(f"{matter}/procedures", "procedures", text="تقديم طلب التنفيذ وفتح الملف",
                  done_on=demo.day(-95))
        demo.post(f"{matter}/procedures", "procedures", text="تبليغ المدين الإخطار التنفيذي",
                  done_on=demo.day(-demo.rng.randrange(60, 90)))
        if number % 2 == 0:
            demo.post(f"{matter}/tasks", "tasks", kind="request", assignee_id=lawyer,
                      text=demo.rng.choice(("طلب حجز على أموال المدين", "طلب منع سفر", "طلب حبس المدين")),
                      due_on=demo.day(demo.rng.randrange(-3, 12)))
        if number < 9:  # the last file has collected nothing yet
            seed_exec_money(demo, execution, number, value)
    return execs


def seed_exec_money(demo: Demo, execution: dict, number: int, value: int) -> None:
    """Payments by the debtor, then handovers: all, part or none of what was collected."""
    url = f"/api/execs/{execution['id']}"
    collected = 0
    for index in range(1 + number % 3):
        amount = value // 10 // 50 * 50 * demo.rng.choice((1, 2))
        body = {"amount": str(amount), "paid_on": demo.day(-50 + index * 20), "notes": f"الدفعة رقم {index + 1}"}
        if index == 0 and number % 2 == 0:
            receipt = demo.upload(f"/api/matters/{execution['id']}/attachments",
                                  f"سند قبض تنفيذ {number + 1}.pdf", tiny_pdf(f"exec {number + 1}"))
            body["receipt_attachment_id"] = receipt["id"]
        demo.post(f"{url}/payments", "exec_payments", **body)
        collected += amount
    if number % 3 == 0:  # all of it, in two instalments
        shares = [collected // 2, collected - collected // 2]
    elif number % 3 == 1:  # about half; the rest is still in the office
        shares = [collected // 2]
    else:
        shares = []
    for index, share in enumerate(shares):
        demo.post(f"{url}/disbursements", "handovers", amount=str(share), method=("cash", "cheque")[index],
                  handed_on=demo.day(-8 + index * 5), handled_by_id=execution["lawyer"])


# ----- office files -----

def seed_office_files(demo: Demo, clients: list[dict], lawyers: list[str]) -> list[dict]:
    companies = [c for c in clients if c["type"] == "company"]
    specs = [("company", f"تأسيس وتسجيل {companies[0]['name']}", companies[0]),
             ("company", f"تعديل عقد تأسيس {companies[1]['name']}", companies[1]),
             ("company", f"زيادة رأس مال {companies[2]['name']}", companies[2]),
             ("company", f"تصفية {companies[3]['name']}", companies[3]),
             ("land", "نقل ملكية أرض في حوارة", clients[2]),
             ("land", "تسجيل مجدد لأرض في عصيرة الشمالية", clients[8]),
             ("land", "إفراز قطعة أرض في بيت فوريك", clients[12]),
             ("general", "صياغة عقد إيجار تجاري", clients[4]),
             ("general", "استشارة حول عقد توريد", clients[20]),
             ("general", "تصديق وكالة دورية", clients[6])]
    company_status = ("being_formed", "registered", "registered", "in_liquidation")
    files = []
    for number, (kind, title, client) in enumerate(specs):
        lawyer = lawyers[number % len(lawyers)]
        closed = number == 9
        body = {"title": title, "internal_no": f"D-O-{number + 1:02d}", "kind": kind, "client_id": client["id"],
                "lawyer_id": lawyer, "status": "closed" if closed else "open",
                "opened_on": demo.day(-demo.rng.randrange(40, 170)), "agreed_fee": str(demo.money(800, 4000, 200))}
        if closed:
            body.update(closed_on=demo.day(-5), close_reason="أُنجزت المعاملة")
        if kind == "company":
            body["company"] = {"company_name": client["name"], "company_type": "مساهمة خصوصية",
                               "registration_no": client["national_id"], "registrar": "مراقب الشركات – رام الله",
                               "legal_status": company_status[number]}
        if kind == "land":
            body["land"] = {"parcel_no": str(demo.rng.randrange(1, 200)), "basin_no": str(demo.rng.randrange(1, 30)),
                            "area_name": title.split(" في ")[1], "size": str(demo.money(300, 4000, 25)),
                            "procedure_type": title.split()[0], "registry_office": "دائرة تسجيل أراضي نابلس"}
        office_file = demo.post("/api/office-files", "office_files", **body)
        office_file.update(client=client, lawyer=lawyer)
        files.append(office_file)

        matter = f"/api/matters/{office_file['id']}"
        demo.post(f"{matter}/procedures", "procedures", text="استلام الأوراق من الموكل", done_on=demo.day(-30))
        demo.post(f"{matter}/expenses", "file_expenses", description="رسوم المعاملة الرسمية", kind="paid_fee",
                  amount=str(demo.money(50, 600, 10)), spent_on=demo.day(-demo.rng.randrange(1, 30)))
        if not closed:
            seed_tasks(demo, office_file["id"], number, [lawyer, lawyers[(number + 1) % len(lawyers)]],
                       ("إعداد مسودة العقد", "مراجعة دائرة التسجيل", "تصديق الأوراق", "متابعة المعاملة",
                        "توقيع الأطراف"))
            seed_papers(demo, office_file["id"], number)
        if number % 2 == 0:
            demo.post(f"{matter}/tasks", "tasks", kind="upcoming_procedure", assignee_id=lawyer,
                      text="إيداع المعاملة لدى الدائرة المختصة", due_on=demo.day(demo.rng.randrange(1, 14)))
    return files


# ----- money -----

LINES = (("أتعاب محاماة", "fees", 400, 2500), ("رسوم محكمة", "court_fees", 50, 400),
         ("مصاريف متابعة", "expenses", 30, 250))


def invoice_lines(demo: Demo, count: int) -> list[dict]:
    return [{"description": text, "kind": kind, "amount": str(demo.money(low, high, 10))}
            for text, kind, low, high in LINES[:count]]


def add_installment(demo: Demo, matter_id: str, amount: str, due: int, **extra) -> dict:
    return demo.post(f"/api/matters/{matter_id}/fee-installments", "fee_installments", amount=amount,
                     due_on=demo.day(due), **extra)


def add_receipt(demo: Demo, client_id: str, amount: str, days_ago: int, allocations: list[dict]) -> dict:
    method = demo.rng.choice(("cash", "cash", "transfer", "cheque"))
    reference = None if method == "cash" else f"{'TR' if method == 'transfer' else 'CH'}-{demo.money(1000, 9999, 1)}"
    return demo.post("/api/receipts", "receipts", client_id=client_id, amount=amount, method=method,
                     reference=reference, received_on=demo.day(-days_ago), allocations=allocations)


def seed_money(demo: Demo, cases: list[dict], execs: list[dict], files: list[dict]) -> None:
    """20 invoices in every state, their receipts, and fee instalments."""
    live = [case for case in cases if case["status"] != "closed"]
    matters = live[:14] + execs[:3] + files[:3]
    plans = ["paid"] * 7 + ["partial"] * 4 + ["unpaid"] * 5 + ["draft"] * 2 + ["cancelled"] * 2
    demo.rng.shuffle(matters)
    paid_count = 0
    for number, (matter, plan) in enumerate(zip(matters, plans)):
        issued_ago = 150 - number * 7  # older invoices get the lower numbers
        lines = invoice_lines(demo, 2 if number == 7 else 1 + number % 3)
        invoice = demo.post("/api/invoices", "invoices", matter_id=matter["id"], lines=lines,
                            due_on=demo.day(-issued_ago + 30))
        demo.counts[f"invoices_{plan}"] += 1
        if number == 8:  # an instalment tied to the fees line: paid through that line
            add_installment(demo, matter["id"], lines[0]["amount"], -issued_ago + 30,
                            invoice_line_id=invoice["lines"][0]["id"])
        if plan == "draft":
            continue
        demo.post(f"/api/invoices/{invoice['id']}/issue", issued_on=demo.day(-issued_ago))
        if plan == "cancelled":
            demo.post(f"/api/invoices/{invoice['id']}/cancel")
            continue
        days_ago = max(issued_ago - demo.rng.randrange(1, 10), 0)
        client_id, total = invoice["client_id"], invoice["total"]
        if plan == "paid":
            receipt = add_receipt(demo, client_id, total, days_ago, [{"invoice_id": invoice["id"]}])
            paid_count += 1
            if paid_count <= 2:
                proof = demo.upload(f"/api/clients/{client_id}/attachments", f"سند قبض {paid_count}.pdf",
                                    tiny_pdf(f"receipt {paid_count}"))
                demo.patch(f"/api/receipts/{receipt['id']}", receipt_attachment_id=proof["id"])
        elif plan == "partial" and number == 7:  # one whole line of a two-line invoice
            line = invoice["lines"][0]
            add_receipt(demo, client_id, line["amount"], days_ago, [{"invoice_line_id": line["id"]}])
        elif plan == "partial":
            amount = str(int(float(total)) // 2)
            add_receipt(demo, client_id, amount, days_ago, [{"invoice_id": invoice["id"]}])

    seed_installments(demo, live)
    seed_odd_receipts(demo, live)


def seed_installments(demo: Demo, live: list[dict]) -> None:
    """Three agreed fees split into instalments: the first paid, the second late, the third later."""
    for index, case in enumerate(live[14:17]):
        part = str(demo.money(400, 1200, 100))
        first, _, _ = [add_installment(demo, case["id"], part, due) for due in (-60 + index, -10 - index, 30 + index)]
        add_receipt(demo, case["client"]["id"], part, 55, [{"fee_installment_id": first["id"]}])


def seed_odd_receipts(demo: Demo, live: list[dict]) -> None:
    """One receipt with money left over (credit) and one that was voided."""
    credit, voided = live[17], live[18]
    item = add_installment(demo, credit["id"], "600", 15)
    add_receipt(demo, credit["client"]["id"], "1000", 6, [{"fee_installment_id": item["id"]}])
    wrong = add_receipt(demo, voided["client"]["id"], "250", 3, [])
    demo.post(f"/api/receipts/{wrong['id']}/void", reason="أُدخل المبلغ مرتين بالخطأ")
    demo.counts["voided_receipts"] += 1


def seed_office_expenses(demo: Demo, categories: dict[str, str]) -> None:
    """The office's own costs over six months, a few with a scanned voucher."""
    rows = []  # (category, description, amount, days ago)
    for month in range(6):
        ago = month * 30
        rows += [("إيجار", "إيجار المكتب الشهري", 1500, ago + 2),
                 ("كهرباء وماء", "فاتورة الكهرباء والماء", demo.money(180, 420, 5), ago + 6),
                 ("اتصالات وإنترنت", "اشتراك الإنترنت والهاتف", demo.money(120, 220, 5), ago + 9)]
    for index in range(4):
        rows.append(("قرطاسية ومطبوعات", "ورق وأحبار وملفات", demo.money(60, 350, 5), 12 + index * 41))
    for index in range(3):
        rows.append(("رواتب وأجور", "راتب موظف الاستقبال", 2200, 1 + index * 30))
        rows.append(("ضيافة", "قهوة وضيافة للمكتب", demo.money(40, 150, 5), 15 + index * 47))
    rows += [("صيانة", "صيانة آلة التصوير", 260, 33), ("صيانة", "صيانة المكيف", 180, 118)]

    for number, (category, description, amount, ago) in enumerate(rows):
        body = {"description": description, "amount": str(amount), "spent_on": demo.day(-ago),
                "category_id": categories.get(category)}
        if number in (0, 1, 3, 18):
            voucher = demo.upload("/api/attachments", f"إيصال {description} {number + 1}.pdf",
                                  tiny_pdf(f"voucher {number + 1}"))
            body["voucher_attachment_id"] = voucher["id"]
        demo.post("/api/expenses", "office_expenses", **body)


def seed_attachments(demo: Demo, clients: list[dict], cases: list[dict], categories: list[str]) -> None:
    category = {"category_id": categories[0]} if categories else {}
    for number, client in enumerate(clients[:4]):
        demo.upload(f"/api/clients/{client['id']}/attachments", f"وكالة {client['name']}.pdf",
                    tiny_pdf(f"power of attorney {number + 1}"), **category)
    for number, case in enumerate(cases[:5]):
        demo.upload(f"/api/matters/{case['id']}/attachments", "لائحة الدعوى.pdf",
                    tiny_pdf(f"statement of claim {number + 1}"), **category)
    demo.upload(f"/api/matters/{cases[0]['id']}/attachments", "صورة العقار.png", tiny_png())


def fill(demo: Demo) -> None:
    lawyers = seed_lawyers(demo)
    expense_categories, attachment_categories = seed_categories(demo)
    clients = seed_clients(demo)
    cases = seed_cases(demo, clients, lawyers)
    execs = seed_execs(demo, clients, lawyers, cases)
    files = seed_office_files(demo, clients, lawyers)
    seed_money(demo, cases, execs, files)
    seed_office_expenses(demo, expense_categories)
    seed_attachments(demo, clients, cases, attachment_categories)


# ----- choosing the office -----

def find_admin(email: str | None) -> tuple[User | None, str]:
    """The admin to act as, or (None, why not)."""
    with SessionLocal() as db:
        admins = select(User).where(User.role == UserRole.admin, User.is_active.is_(True),
                                    User.deleted_at.is_(None))
        if email:
            user = db.scalar(admins.where(User.email == email.strip().lower()))
            return user, "" if user else "No active admin has this email."
        offices = db.scalars(select(Office.id)).all()
        if len(offices) != 1:
            return None, f"Found {len(offices)} offices; say which one with --email <its admin's email>."
        user = db.scalar(admins.where(User.office_id == offices[0]).order_by(User.created_at, User.id).limit(1))
        return user, "" if user else "The office has no active admin."


def already_seeded(office_id: uuid.UUID) -> bool:
    with SessionLocal(info={"office_id": office_id}) as db:  # deleted files count: their numbers stay taken
        return db.scalar(select(Matter.id).where(
            Matter.office_id == office_id, Matter.internal_no.startswith(PREFIX)).limit(1)) is not None


def seed_demo(email: str | None = None) -> str:
    """Add the demo data to one office and return a short summary."""
    admin, problem = find_admin(email)
    if admin is None:
        return f"Nothing added. {problem}"
    if already_seeded(admin.office_id):
        return f"Nothing added. This office already has files numbered {PREFIX}…, so it was seeded before."
    auth = AuthContext(user_id=admin.id, office_id=admin.office_id, role=UserRole.admin,
                       session_id=uuid.uuid4(), must_change_password=False)
    # Instead of logging in, tell the app who is calling. Only for this process, and only until "finally".
    app.dependency_overrides[get_auth] = lambda: auth
    try:
        demo = Demo(TestClient(app, base_url="https://testserver", raise_server_exceptions=False), auth)
        fill(demo)
    finally:
        app.dependency_overrides.pop(get_auth, None)
    counts = "\n".join(f"  {name}: {number}" for name, number in demo.counts.items())
    return (f"Demo data added:\n{counts}\n"
            "The demo lawyers have no known password: set one from the users page.")
