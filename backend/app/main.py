from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.exc import DBAPIError

from app.api import (
    attachments,
    audit,
    auth,
    cases,
    clients,
    dashboard,
    deadlines,
    exec_money,
    execs,
    expenses,
    fee_installments,
    finance_summary,
    invoices,
    lists,
    matter_items,
    matter_people,
    meta,
    office,
    office_files,
    receipts,
    search,
    sessions,
    stages,
    users,
)
from app.core.config import settings

app = FastAPI(title="Legal Office API")

RULE_PREFIX = "rule: "

# The frontend uses style="" attributes, so only styles may be inline. Scripts are all files.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
}


# The API's own help pages (Swagger) load scripts from a CDN, so they skip the content policy.
DOCS_PATHS = ("/docs", "/redoc")


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        if name == "Content-Security-Policy" and request.url.path.startswith(DOCS_PATHS):
            continue
        response.headers.setdefault(name, value)  # keep what an endpoint already set
    return response


class FrontendFiles(StaticFiles):
    """Serves the frontend, but not its tests or notes.

    The browser may keep the files, but must ask each time whether they changed (a short 304 answer
    if not), so an update shows without clearing the cache. The fonts never change: they are left out.
    """

    async def get_response(self, path: str, scope):
        if path.split("/")[0] == "tests" or path.endswith(".md"):
            raise StarletteHTTPException(status_code=404)
        response = await super().get_response(path, scope)
        if path.split("/")[0] != "fonts":
            response.headers["Cache-Control"] = "no-cache"
        return response


def rule_message(error: DBAPIError) -> str | None:
    """The message of a database rule (migration 0004), or None for any other database error."""
    text = str(error.orig) if error.orig is not None else ""
    if RULE_PREFIX not in text:
        return None
    return text.split(RULE_PREFIX, 1)[1].splitlines()[0].strip()


@app.exception_handler(DBAPIError)
async def database_rule_handler(request: Request, error: DBAPIError):
    """A database rule refused the change: answer 409 with its message instead of a crash."""
    message = rule_message(error)
    if message is None:
        raise error
    return JSONResponse(status_code=409, content={"detail": message})

app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(clients.router, prefix="/api")
app.include_router(cases.router, prefix="/api")
app.include_router(stages.router, prefix="/api")
app.include_router(sessions.router, prefix="/api")
app.include_router(deadlines.router, prefix="/api")
app.include_router(matter_people.router, prefix="/api")
app.include_router(matter_items.router, prefix="/api")
app.include_router(lists.router, prefix="/api")
app.include_router(expenses.router, prefix="/api")
app.include_router(attachments.router, prefix="/api")
app.include_router(execs.router, prefix="/api")
app.include_router(exec_money.router, prefix="/api")
app.include_router(office_files.router, prefix="/api")
app.include_router(invoices.router, prefix="/api")
app.include_router(fee_installments.router, prefix="/api")
app.include_router(receipts.router, prefix="/api")
app.include_router(finance_summary.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(search.router, prefix="/api")
app.include_router(audit.router, prefix="/api")
app.include_router(office.router, prefix="/api")
app.include_router(meta.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}


# The frontend is served from the same origin, so the SameSite=strict cookies work.
# This must stay last: a mount at "/" catches every path declared after it.
if settings.frontend_dir.is_dir():
    app.mount("/", FrontendFiles(directory=settings.frontend_dir, html=True), name="frontend")
