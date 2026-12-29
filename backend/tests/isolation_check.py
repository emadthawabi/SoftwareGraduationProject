"""Office isolation check: every API route, office A's login with office B's ids in path, query and body.
Run by test_isolation.py, or alone: .venv/bin/python tests/isolation_check.py [-v]
A new route or a new id field that it does not know is reported as a problem: add it to the tables below.
SQLite only; the database, storage and secret are private to this script."""
import copy, json, os, re, shutil, sys, tempfile, uuid
from datetime import date, timedelta
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="iso_"))
DB, TEMPLATE = WORK / "t.db", WORK / "template.db"
os.environ.update(DATABASE_URL=f"sqlite:///{DB}", JWT_SECRET="test-secret-not-used-in-production-000000",
                  STORAGE_DIR=str(WORK / "storage"), APP_DATABASE_URL="", PLATFORM_DATABASE_URL="")
sys.dont_write_bytecode = True
BACKEND = Path(os.environ.get("BACKEND", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(BACKEND))
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from app.core.security import hash_password, require_admin, require_password_changed, get_auth
from app.db.base import Base
from app.db.session import SessionLocal, engine
assert engine.dialect.name == "sqlite", "only on its own SQLite file"
from app.main import app
from app.models.office import Office, User, UserRole
from app.services.default_lists import add_default_lists

PW = "Correct-horse-1"; HASH = hash_password(PW)
TODAY = date.today(); d = lambda n: (TODAY + timedelta(days=n)).isoformat()
PDF = ("f.pdf", b"%PDF-1.4 x", "application/pdf")

# ---------------------------------------------------------------- routes
OUTSIDE = ("/api/platform", "/api/trial-requests")  # no office login: see test_platform.py
def all_routes():
    """(method, path) -> route. app.routes hides included routers in this FastAPI version, so open them."""
    found = {}
    for r in app.routes:
        for x in (r.original_router.routes if hasattr(r, "original_router") else [r]):
            if hasattr(x, "original_router"): continue  # a router inside a router: only the platform has one
            path = ("/api" + x.path) if hasattr(r, "original_router") else getattr(x, "path", "")
            if path.startswith("/api/") and not path.startswith(OUTSIDE):
                for m in x.methods: found[(m, path)] = x
    spec = {(m.upper(), p) for p, ops in app.openapi()["paths"].items() for m in ops if not p.startswith(OUTSIDE)}
    assert spec == set(found), spec ^ set(found)
    return found
ROUTES = all_routes(); SPEC = app.openapi()

def deps(dependant, out=None):
    out = set() if out is None else out
    for x in dependant.dependencies: out.add(x.call); deps(x, out)
    return out

# ---------------------------------------------------------------- data
def http(email=None):
    c = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    if email: assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c

def make_office(tag):
    with SessionLocal() as db:
        o = Office(name=f"office {tag}"); db.add(o); db.flush()
        for role in ("admin", "lawyer", "secretary"):
            db.add(User(office_id=o.id, name=f"{role} {tag}", email=f"{role}@{tag.lower()}.com", password_hash=HASH,
                        role=UserRole(role), must_change_password=False))
        add_default_lists(db, o.id); db.commit()
        return str(o.id)

def world(c, tag):
    """One full set of records. Every text holds the tag."""
    def post(url, **b):
        r = c.post("/api" + url, json=b); assert r.status_code in (200, 201), (url, b, r.status_code, r.text); return r.json()
    def up(url, **f):
        r = c.post("/api" + url, files={"file": (f"{tag}.pdf",) + PDF[1:]}, data=f); assert r.status_code == 201, r.text
        return r.json()["id"]
    w = {}
    for role in ("lawyer", "secretary", "extra"):
        w["user_" + role] = post("/users", name=f"{tag} {role}", email=f"{role}.{tag}@w.com".lower(), role="lawyer",
                                 temporary_password=PW)["id"]
    w["user"] = w["user_lawyer"]
    for n in ("client", "client2", "client_free"): w[n] = post("/clients", type="individual", name=f"{tag} {n}")["id"]
    w["cat_e"] = post("/lists", kind="expense_category", name=f"{tag} e")["id"]
    w["cat_a"] = post("/lists", kind="attachment_category", name=f"{tag} a")["id"]
    w["case"] = post("/cases", title=f"{tag} case", internal_no=f"{tag}-1", client_id=w["client"], lawyer_id=w["user"],
                     agreed_fee="5000")["id"]
    M = f"/matters/{w['case']}"
    post(M + "/clients", client_id=w["client2"])
    w["opponent"] = post(f"/cases/{w['case']}/opponents", name=f"{tag} opp")["id"]
    w["att_case"] = up(M + "/attachments", category_id=w["cat_a"])
    w["att_client"] = up(f"/clients/{w['client']}/attachments")
    w["att_office"] = up("/attachments")
    w["stage0"] = post(f"/cases/{w['case']}/stages", level="first_instance", case_no=f"{tag}-s0", started_on=d(-90))["id"]
    w["stage"] = post(f"/cases/{w['case']}/stages", level="appeal", case_no=f"{tag}-s", started_on=d(-9))["id"]
    S = f"/stages/{w['stage']}"
    w["session0"] = post(S + "/sessions", scheduled_at=d(1) + "T09:00:00Z", notes=tag, attending_lawyer_id=w["user"])["id"]
    w["session"] = post(S + "/sessions", scheduled_at=d(3) + "T09:00:00Z", notes=tag, attending_lawyer_id=w["user"])["id"]
    w["judgment"] = post(S + "/judgments", kind="judgment", issued_on=d(-3), result=tag)["id"]
    w["deadline"] = post(M + "/deadlines", kind="appeal", starts_on=d(-5), duration_days=8, trigger_event=tag)["id"]
    w["procedure"] = post(M + "/procedures", text=tag, done_on=d(-1))["id"]
    w["required"] = post(M + "/required", text=tag, due_on=d(1))["id"]
    w["task"] = post(M + "/tasks", text=tag, due_on=d(-1), assignee_id=w["user"])["id"]
    w["expense"] = post(M + "/expenses", description=tag, amount="70", category_id=w["cat_e"])["id"]
    post("/expenses", description=tag + " office", amount="33", voucher_attachment_id=w["att_office"])
    w["exec"] = post("/execs", internal_no=f"{tag}-2", exec_no=f"{tag}-x", client_id=w["client"], lawyer_id=w["user"],
                     debtor_name=f"{tag} debtor", value="9000", original_case_id=w["case"])["id"]
    w["att_exec"] = up(f"/matters/{w['exec']}/attachments")
    w["debtor"] = post(f"/execs/{w['exec']}/debtors", name=f"{tag} debtor2")["id"]
    w["payment"] = post(f"/execs/{w['exec']}/payments", amount="500", notes=tag)["id"]
    post(f"/execs/{w['exec']}/payments", amount="500", notes=tag)
    w["disb"] = post(f"/execs/{w['exec']}/disbursements", amount="200", notes=tag)["id"]
    w["ofile"] = post("/office-files", title=f"{tag} ofile", internal_no=f"{tag}-3", kind="company", agreed_fee="800",
                      client_id=w["client"], lawyer_id=w["user"], company={"company_name": f"{tag} co"})["id"]
    inv = post("/invoices", matter_id=w["case"], number=f"{tag}-D", notes=tag, lines=[{"description": tag, "amount": "300"}])
    w["invoice"], w["line"] = inv["id"], inv["lines"][0]["id"]
    inv = post("/invoices", matter_id=w["case"], number=f"{tag}-I", notes=tag, lines=[{"description": tag, "amount": "400"}])
    w["invoice_i"], w["line_i"] = inv["id"], inv["lines"][0]["id"]
    post(f"/invoices/{w['invoice_i']}/issue")
    w["inst"] = post(M + "/fee-installments", amount="300", due_on=d(-2))["id"]
    w["inst2"] = post(M + "/fee-installments", amount="250", due_on=d(-2))["id"]
    r = post("/receipts", client_id=w["client"], amount="1000", reference=tag, allocations=[{"invoice_id": w["invoice_i"], "amount": "100"}])
    w["receipt"], w["allocation"] = r["id"], r["allocations"][0]["id"]
    return w

# ---------------------------------------------------------------- requests: valid(w) for every write route
SEG = {"users": "user", "clients": "client", "cases": "case", "opponents": "opponent", "stages": "stage", "sessions": "session",
       "judgments": "judgment", "deadlines": "deadline", "matters": "case", "procedures": "procedure", "required": "required",
       "tasks": "task", "lists": "cat_e", "expenses": "expense", "attachments": "att_case", "execs": "exec", "debtors": "debtor",
       "exec-payments": "payment", "exec-disbursements": "disb", "office-files": "ofile", "invoices": "invoice",
       "invoice-lines": "line", "fee-installments": "inst", "receipts": "receipt", "allocations": "allocation"}
def keys_of(method, path):
    keys = []
    for seg in re.findall(r"([\w-]+)/\{", path):
        k = "user" if seg == "lawyers" else SEG[seg]
        if (method, path) == ("DELETE", "/api/clients/{client_id}"): k = "client_free"
        if (method, path) == ("DELETE", "/api/matters/{matter_id}/clients/{client_id}") and k == "client": k = "client2"
        keys.append(k)
    return keys
def url_of(path, ids):
    it = iter(ids); return re.sub(r"\{\w+\}", lambda _: str(next(it)), path)

n = 0
def fresh():
    global n; n += 1; return f"NEW-{n}"
def bodies(method, path, w):
    """Valid bodies that together hold every id field of the route. ('json'|'form', body)"""
    att, usr = w["att_case"], w["user_extra"]
    J = lambda *b: [("json", x) for x in b]
    exp = dict(description="x", amount="5", category_id=w["cat_e"])
    table = {
     ("POST", "/users"): J(dict(name="n", email=f"{fresh()}@x.com", role="admin", temporary_password=PW)),
     ("PATCH", "/users/{user_id}"): J(dict(name="n")), ("POST", "/users/{user_id}/reset-password"): J(dict(temporary_password=PW)),
     ("POST", "/clients"): J(dict(type="individual", name="n")), ("PATCH", "/clients/{client_id}"): J(dict(name="n")),
     ("POST", "/cases"): J(dict(title="t", internal_no=fresh(), client_id=w["client"], lawyer_id=usr)),
     ("PATCH", "/cases/{case_id}"): J(dict(title="t")),
     ("POST", "/cases/{case_id}/opponents"): J(dict(name="n")), ("PATCH", "/opponents/{opponent_id}"): J(dict(name="n")),
     ("POST", "/cases/{case_id}/stages"): J(dict(level="appeal", previous_stage_id=w["stage0"])),
     ("PATCH", "/stages/{stage_id}"): J(dict(previous_stage_id=w["stage0"])),
     ("POST", "/stages/{stage_id}/sessions"): J(dict(scheduled_at=d(4) + "T09:00:00Z", attending_lawyer_id=usr,
          substituting_for_id=w["user"], previous_session_id=w["session0"], minutes_attachment_id=att)),
     ("PATCH", "/sessions/{session_id}"): J(dict(attending_lawyer_id=usr, substituting_for_id=w["user"],
          previous_session_id=w["session0"], minutes_attachment_id=att)),
     ("POST", "/stages/{stage_id}/judgments"): J(dict(kind="judgment", issued_on=d(0), copy_attachment_id=att)),
     ("PATCH", "/judgments/{judgment_id}"): J(dict(copy_attachment_id=att)),
     ("POST", "/matters/{matter_id}/deadlines"): J(dict(kind="appeal", judgment_id=w["judgment"])),
     ("PATCH", "/deadlines/{deadline_id}"): J(dict(judgment_id=w["judgment"])),
     ("POST", "/deadlines/{deadline_id}/verify"): J(dict(approved_on=d(1), change_reason="x")),
     ("POST", "/matters/{matter_id}/clients"): J(dict(client_id=w["client_free"])),
     ("POST", "/matters/{matter_id}/lawyers"): J(dict(user_id=usr, role="assistant")),
     ("PATCH", "/matters/{matter_id}/lawyers/{user_id}"): J(dict(role="assistant")),
     ("POST", "/matters/{matter_id}/procedures"): J(dict(text="x", done_on=d(0), stage_id=w["stage"])),
     ("PATCH", "/procedures/{item_id}"): J(dict(stage_id=w["stage"])),
     ("POST", "/matters/{matter_id}/required"): J(dict(text="x", attachment_id=att)), ("PATCH", "/required/{item_id}"): J(dict(attachment_id=att)),
     ("POST", "/matters/{matter_id}/tasks"): J(dict(text="x", attachment_id=att, assignee_id=usr)),
     ("PATCH", "/tasks/{item_id}"): J(dict(attachment_id=att, assignee_id=usr)),
     ("POST", "/lists"): J(dict(kind="expense_category", name=fresh())), ("PATCH", "/lists/{item_id}"): J(dict(name=fresh())),
     ("POST", "/expenses"): J(dict(exp, matter_id=w["case"], voucher_attachment_id=att), dict(exp, voucher_attachment_id=w["att_office"])),
     ("POST", "/matters/{matter_id}/expenses"): J(dict(exp, voucher_attachment_id=att)),
     ("PATCH", "/expenses/{expense_id}"): J(dict(category_id=w["cat_e2"] if "cat_e2" in w else w["cat_e"], voucher_attachment_id=att)),
     ("POST", "/attachments"): [("form", dict(matter_id=w["case"], category_id=w["cat_a"])), ("form", dict(client_id=w["client"]))],
     ("POST", "/matters/{matter_id}/attachments"): [("form", dict(category_id=w["cat_a"]))],
     ("POST", "/clients/{client_id}/attachments"): [("form", dict(category_id=w["cat_a"]))],
     ("PATCH", "/attachments/{attachment_id}"): J(dict(category_id=w["cat_a"])),
     ("POST", "/execs"): J(dict(internal_no=fresh(), exec_no="1", client_id=w["client"], lawyer_id=usr, original_case_id=w["case"], debtor_name="q")),
     ("PATCH", "/execs/{exec_id}"): J(dict(original_case_id=w["case"])),
     ("POST", "/execs/{exec_id}/debtors"): J(dict(name="n")), ("PATCH", "/debtors/{debtor_id}"): J(dict(name="n")),
     ("POST", "/execs/{exec_id}/payments"): J(dict(amount="5", receipt_attachment_id=w["att_exec"])),
     ("PATCH", "/exec-payments/{payment_id}"): J(dict(receipt_attachment_id=w["att_exec"])),
     ("POST", "/execs/{exec_id}/disbursements"): J(dict(amount="5", client_id=w["client"], handled_by_id=usr, receipt_attachment_id=w["att_exec"])),
     ("PATCH", "/exec-disbursements/{item_id}"): J(dict(client_id=w["client"], handled_by_id=usr, receipt_attachment_id=w["att_exec"])),
     ("POST", "/office-files"): J(dict(title="t", internal_no=fresh(), client_id=w["client"], lawyer_id=usr)),
     ("PATCH", "/office-files/{file_id}"): J(dict(title="t", company=dict(company_name="z"))),
     ("POST", "/invoices"): J(dict(matter_id=w["case"], client_id=w["client"], lines=[dict(description="x", amount="1")])),
     ("PATCH", "/invoices/{invoice_id}"): J(dict(client_id=w["client2"])),
     ("POST", "/invoices/{invoice_id}/lines"): J(dict(description="x", amount="1")), ("PATCH", "/invoice-lines/{line_id}"): J(dict(description="y")),
     ("POST", "/matters/{matter_id}/fee-installments"): J(dict(amount="300", invoice_line_id=w["line"])),
     ("PATCH", "/fee-installments/{item_id}"): J(dict(invoice_line_id=w["line"])),
     ("POST", "/receipts"): J(*[dict(client_id=w["client"], amount="50", receipt_attachment_id=w["att_client"], received_by_id=usr, allocations=[a])
          for a in ({"invoice_id": w["invoice_i"]}, {"invoice_line_id": w["line_i"]}, {"fee_installment_id": w["inst2"]})]),
     ("PATCH", "/receipts/{receipt_id}"): J(dict(receipt_attachment_id=w["att_client"], received_by_id=usr)),
     ("POST", "/receipts/{receipt_id}/allocations"): J({"invoice_id": w["invoice_i"]}, {"invoice_line_id": w["line_i"]}, {"fee_installment_id": w["inst2"]}),
     ("PATCH", "/office"): J(dict(name="n")),
    }
    return table.get((method, path[4:]), [(None, None)])
OPEN = {("GET", "/api/health"), ("POST", "/api/auth/login"), ("POST", "/api/auth/refresh"), ("POST", "/api/auth/logout")}
SELF = {("GET", "/api/auth/me"), ("POST", "/api/auth/change-password")}   # only the caller's own record
ADMIN = {("GET", "/api/audit"), ("PATCH", "/api/office"), ("POST", "/api/lists"), ("PATCH", "/api/lists/{item_id}"), ("DELETE", "/api/lists/{item_id}")} \
        | {k for k in ROUTES if k[1].startswith("/api/users") and k[1] != "/api/users/directory"}

def send(c, method, path, ids, kind=None, body=None, params=None):
    kw = {"params": params or {}}
    if kind == "json": kw["json"] = body
    if kind == "form": kw.update(data=body, files={"file": PDF})
    return c.request(method, url_of(path, ids), **kw)

# ---------------------------------------------------------------- database checks
def restore(): engine.dispose(); shutil.copy(TEMPLATE, DB)
HAS_MONEY = "archive it instead"
def remove(path, ids):
    """Delete through the API; a file with money is refused there, so mark it deleted in the database."""
    r = ca.delete(url_of(path, ids))
    if r.status_code == 409 and HAS_MONEY in r.text:
        with engine.begin() as con:
            for name in ("matters", "cases", "execs", "ofiles"):
                t = Base.metadata.tables[name]
                con.execute(update(t).where(t.c.id == uuid.UUID(ids[0])).values(deleted_at=func.current_timestamp()))
        return
    assert r.status_code in (200, 204), (path, r.text)
def dump(office=None):
    out = {}
    with engine.connect() as con:
        for t in Base.metadata.sorted_tables:
            q = select(t)
            if office: q = q.where((t.c.id if t.name == "offices" else t.c.office_id) == uuid.UUID(office))
            out[t.name] = sorted(map(repr, con.execute(q).all()))
    return out
def cross_links():
    """Every foreign key whose two rows are in different offices."""
    bad = []
    with engine.connect() as con:
        owner = {t.name: dict(con.execute(select(t.c.id, t.c.office_id)).all()) for t in Base.metadata.sorted_tables if "office_id" in t.c}
        for t in Base.metadata.sorted_tables:
            if "office_id" not in t.c: continue
            for col in t.c:
                for fk in col.foreign_keys:
                    if fk.column.table.name not in owner or fk.column.name != "id": continue
                    for off, v in con.execute(select(t.c.office_id, col).where(col.is_not(None))):
                        if owner[fk.column.table.name].get(v) != off: bad.append((t.name, col.name, str(v)))
    return bad

def uuid_spots(body, at=()):
    if isinstance(body, dict):
        for k, v in body.items(): yield from uuid_spots(v, at + (k,))
    elif isinstance(body, list):
        for i, v in enumerate(body): yield from uuid_spots(v, at + (i,))
    elif isinstance(body, str) and re.fullmatch(r"[0-9a-f-]{36}", body): yield at, body
def put(body, at, value):
    body = copy.deepcopy(body); x = body
    for k in at[:-1]: x = x[k]
    x[at[-1]] = value; return body
def schema_ids(schema, at=""):
    """Names of the uuid fields of a request schema, nested ones too."""
    if "$ref" in schema: schema = SPEC["components"]["schemas"][schema["$ref"].split("/")[-1]]
    for s in schema.get("anyOf", []): yield from schema_ids(s, at)
    if schema.get("format") == "uuid": yield at
    if "items" in schema: yield from schema_ids(schema["items"], at)
    for k, v in schema.get("properties", {}).items(): yield from schema_ids(v, f"{at}.{k}".strip("."))

# ---------------------------------------------------------------- the checks
problems, verdict, oracle, notes = [], {}, [], []
def bad(kind, key, *info): problems.append((kind, " ".join(key), *info)); print("PROBLEM", kind, *key, *info)

Base.metadata.create_all(engine)
OA = make_office("OFA"); ca = http("admin@ofa.com"); A = world(ca, "AAONE"); A2 = world(ca, "AATWO")
def reads(c, w):
    out = {}
    for (m, p) in sorted(ROUTES):
        if m == "GET" and p != "/api/audit":
            r = send(c, m, p, [w[k] for k in keys_of(m, p)]); assert r.status_code == 200, (p, r.text); out[p] = r.content
    for when in ("all", "past", "upcoming"):
        for p in ("/api/sessions", "/api/deadlines"): out[p + when] = c.get(p, params={"when": when}).content
    out["audit"] = c.get("/api/audit", params={"limit": 200}).content
    return out
before = reads(ca, A)
OB = make_office("OFB"); cb = http("admin@ofb.com"); B = world(cb, "BBSECRET")
after = reads(ca, A)
for p in before:
    if before[p] != after[p]: bad("A's answer changed when office B was filled", ("GET", p))
notes.append(f"{len(before)} reads of A byte-identical before/after office B got data")
clients = {r: http(f"{r}@ofa.com") for r in ("lawyer", "secretary")}  # before the copy: a login lives in the database
engine.dispose(); shutil.copy(DB, TEMPLATE)
assert not cross_links(), cross_links()
BASE, B_BASE = dump(), dump(OB)
B_IDS = set(B.values()) | {OB}
restore()
def leaks(r, sent=""):
    text = r.text if "application/pdf" not in r.headers.get("content-type", "") else ""
    return "BBSECRET" in text or "OFB" in text or any(i in text and i not in sent for i in B_IDS)

for key, route in sorted(ROUTES.items(), key=lambda x: (x[0][1], x[0][0])):
    m, p = key; v = verdict[key] = {}
    if key in OPEN: v["note"] = "public by design; takes no ids"; continue
    # -- declared guard
    calls = deps(route.dependant)
    guard = "admin" if require_admin in calls else "user" if require_password_changed in calls else "auth" if get_auth in calls else "NONE"
    v["guard"] = guard
    if guard == "NONE" or (guard == "admin") != (key in ADMIN) or (guard == "auth") != (key in SELF): bad("guard", key, guard)
    # -- nobody logged in
    if send(http(), m, p, [A[k] for k in keys_of(m, p)], *bodies(m, p, A)[0]).status_code != 401: bad("anonymous", key)
    if key in SELF: v["note"] = "works on the caller's own record only"; continue
    keys, own = keys_of(m, p), None
    own = [A[k] for k in keys]
    # -- roles
    for role, c in clients.items():
        r = send(c, m, p, own, *bodies(m, p, A)[0])
        if (r.status_code == 403) != (key in ADMIN) or r.status_code >= 500: bad("role", key, role, r.status_code)
        if m != "GET": restore()
    # -- control: the same request with own ids works
    for kind, body in bodies(m, p, A):
        r = send(ca, m, p, own, kind, body)
        if r.status_code not in (200, 201, 204) and not (m == "DELETE" and HAS_MONEY in r.text): bad("control failed", key, r.status_code, r.text[:200])
        if m != "GET":
            if cross_links(): bad("control made a cross-office link", key)
            if dump(OB) != B_BASE: bad("control changed office B", key)
            restore()
    # -- B's ids in the path (every mix), against a random id
    if keys:
        for mask in range(1, 2 ** len(keys)):
            ids = [(B if mask >> i & 1 else A)[k] for i, k in enumerate(keys)]
            rnd = [str(uuid.uuid4()) if mask >> i & 1 else A[k] for i, k in enumerate(keys)]
            r, z = (send(ca, m, p, x, *bodies(m, p, A)[0]) for x in (ids, rnd))
            if r.status_code != 404: bad("path", key, mask, r.status_code, r.text[:200])
            if (r.status_code, r.text) != (z.status_code, z.text): oracle.append((*key, "path", r.status_code, z.status_code))
            if leaks(r): bad("leak", key, "path")
            if m != "GET" and dump() != BASE: bad("write", key, "path"); restore()
        if len(keys) == 2:                                             # same office, child of another file
            for ids in ([A[keys[0]], A2[keys[1]]], [A2[keys[0]], A[keys[1]]]):
                if send(ca, m, p, ids, *bodies(m, p, A)[0]).status_code != 404: bad("parent/child mismatch", key)
        v["path"] = "404"
    # -- B's ids in the query
    q = [x["name"] for x in SPEC["paths"][p][m.lower()].get("parameters", []) if x["in"] == "query" and list(schema_ids(x["schema"]))]
    for name in q:
        val = {"client_id": B["client"], "matter_id": B["case"], "lawyer_id": B["user"], "attending_lawyer_id": B["user"], "assignee_id": B["user"],
               "user_id": B["user"], "record_id": B["case"], "category_id": B["cat_e"] if "expenses" in p else B["cat_a"]}[name]
        r = send(ca, m, p, own, params={name: val, "when": "all"})
        if r.status_code != 200 or r.json() != []: bad("query", key, name, r.status_code, r.text[:200])
    if q: v["query"] = ",".join(q) + " -> []"
    if m == "GET":
        r = send(ca, m, p, own, params={"q": "BBSECRET", "office_id": OB, "limit": 200, "scope": "all"} if "attach" in p or "expens" in p else {"q": "BBSECRET", "office_id": OB})
        if leaks(r): bad("leak", key, "list or q")
        v["read"] = "no B data"
    # -- B's ids in the body, one at a time, against a random id
    content = SPEC["paths"][p][m.lower()].get("requestBody", {}).get("content", {})
    want = {i for c in content.values() for i in schema_ids(c["schema"])}
    seen = set()
    for (kind, body), (_, bodyB), (_, bodyA2) in zip(bodies(m, p, A), bodies(m, p, B), bodies(m, p, A2)):
        if body is None: continue
        for at, _val in uuid_spots(body):
            name = ".".join(str(x) for x in at if not isinstance(x, int)); seen.add(name)
            foreign = dict(uuid_spots(bodyB))[at]
            r = send(ca, m, p, own, kind, put(body, at, foreign))
            if r.status_code not in (404, 422): bad("body", key, name, r.status_code, r.text[:200])
            if leaks(r, foreign): bad("leak", key, name)
            if dump() != BASE: bad("write", key, name); restore()
            z = send(ca, m, p, own, kind, put(body, at, str(uuid.uuid4())))
            if (r.status_code, r.text) != (z.status_code, z.text): oracle.append((*key, name, r.status_code, z.status_code))
            restore()
            r = send(ca, m, p, own, kind, put(body, at, dict(uuid_spots(bodyA2))[at]))
            v.setdefault("other file, same office", {})[name] = r.status_code; restore()
        # -- fields nobody should be able to set
        extra = dict(office_id=OB, created_by=B["user"], updated_by=B["user"], id=str(uuid.uuid4()), storage_key=f"{OB}/x",
                     deleted_at="2020-01-01T00:00:00Z", archived_at="2020-01-01T00:00:00Z", verified_by_id=B["user"], is_active=False)
        for k in ("matter_id", "client_id", "user_id", "receipt_id", "invoice_id", "stage_id", "exec_id", "case_id"):
            if k not in want: extra[k] = B[{"matter_id": "case", "user_id": "user", "exec_id": "exec", "case_id": "case", "receipt_id": "receipt", "invoice_id": "invoice", "stage_id": "stage", "client_id": "client"}[k]]
        r = send(ca, m, p, own, kind, {**extra, **body}, {"office_id": OB})
        if r.status_code not in (200, 201): bad("injection control", key, r.status_code, r.text[:200])
        if cross_links() or dump(OB) != B_BASE or leaks(r): bad("injection", key, cross_links()[:3])
        restore()
    if want - seen: bad("NOT EXERCISED", key, want - seen)
    if want: v["body"] = ", ".join(sorted(want)) + " refused"
    elif content: v["body"] = "no ids"

# -- soft-deleted records: gone from every route that takes them
deleted = {}
for (m, p) in sorted(ROUTES):
    ks = keys_of(m, p)
    if m != "DELETE" or len(ks) != 1: continue
    gone = "client_free" if p == "/api/clients/{client_id}" else ks[0]
    for alt in ([gone] + (["cat_a"] if gone == "cat_e" else ["att_client", "att_office", "att_exec"] if gone == "att_case" else [])):
        restore(); remove(p, [A[alt]])
        base = dump()
        for (m2, p2) in sorted(ROUTES):
            if (m2, p2) in OPEN | SELF: continue
            k2 = keys_of(m2, p2)
            if alt == "client_free" and k2 == ["client"]: k2 = ["client_free"]
            if gone in ("exec", "ofile") and p2.startswith("/api/matters/{matter_id}") and len(k2) == 1: k2 = [gone]
            for kind, body in bodies(m2, p2, A):
                hit = alt in k2 or (body and A[alt] in json.dumps(body))
                if not hit: continue
                r = send(ca, m2, p2, [A[k] for k in k2], kind, body)
                deleted[(alt, m2, p2)] = r.status_code
                if r.status_code not in (404, 422): print("AFTER-DELETE", alt, m2, p2, r.status_code)
                if dump() != base: engine.dispose(); restore(); remove(p, [A[alt]]); base = dump()
# children of a deleted file
CHILD = {"case": ["opponent", "stage", "session", "judgment", "deadline", "procedure", "required", "task", "expense", "att_case", "invoice", "line", "inst"],
         "exec": ["debtor", "payment", "disb"]}
for parent, kids in CHILD.items():
    restore(); remove("/api/cases/{id}" if parent == "case" else "/api/execs/{id}", [A[parent]])
    for (m, p) in sorted(ROUTES):
        ks = keys_of(m, p)
        if len(ks) == 1 and ks[0] in kids:
            r = send(ca, m, p, [A[ks[0]]], *bodies(m, p, A)[0])
            if r.status_code != 404: bad("child of deleted file", (m, p), r.status_code)
restore()

print(json.dumps({" ".join(k): v for k, v in verdict.items()}, ensure_ascii=False, indent=0) if "-v" in sys.argv else "")
print("routes:", len(ROUTES), "| with checks:", sum("guard" in v for v in verdict.values()), "| after-delete requests:", len(deleted))
print("notes:", notes)
print("EXISTENCE DIFFERENCES (B's id vs random id):"); [print("  ", *o) for o in sorted(set(oracle))]
print("PROBLEMS:", len(problems)); [print("  ", x) for x in problems]
Path(os.environ.get("OUT", WORK / "verdict.json")).write_text(json.dumps({" ".join(k): v for k, v in verdict.items()}, ensure_ascii=False))
shutil.rmtree(WORK, ignore_errors=True)
sys.exit(1 if problems or oracle else 0)
