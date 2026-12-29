import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import text
from sqlalchemy.exc import DataError, DBAPIError, SQLAlchemyError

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
from app.platform import api as platform_api
from app.core.log import RequestLog, set_up_logging
from app.core.request_guard import RequestGuard
from app.db.session import engine

set_up_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Legal Office API",
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)
# Size limits, the other-site check and the security headers: see app/core/request_guard.py.
app.add_middleware(RequestGuard)
# Outermost: it also sees what the guard refuses.
app.add_middleware(RequestLog)

RULE_PREFIX = "rule: "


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


def bad_value_answer() -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "Some of the values are not valid"})


@app.exception_handler(OverflowError)
async def too_large_number_handler(request: Request, error: OverflowError):
    """A number or date beyond what Python or the database can hold."""
    return bad_value_answer()


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, error: RequestValidationError):
    """Say which field is wrong, but never send back what was typed (it may be a password)."""
    errors = [{key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


def rule_message(error: DBAPIError) -> str | None:
    """The message of a database rule (migration 0004), or None for any other database error."""
    text = str(error.orig) if error.orig is not None else ""
    if RULE_PREFIX not in text:
        return None
    return text.split(RULE_PREFIX, 1)[1].splitlines()[0].strip()


@app.exception_handler(DBAPIError)
async def database_rule_handler(request: Request, error: DBAPIError):
    """A database rule refused the change: answer 409 with its message instead of a crash."""
    if getattr(error.orig, "sqlstate", None) == "40P01":  # deadlock: the database cancelled this one
        return JSONResponse(status_code=409, content={"detail": "Someone else was changing this, try again"})
    if isinstance(error, DataError):  # a value the database cannot hold
        return bad_value_answer()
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
app.include_router(platform_api.public_router, prefix="/api")
app.include_router(platform_api.router, prefix="/api")


@app.get("/api/health")
def health():
    """For uptime checks: 503 when the database does not answer."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Health check: the database does not answer")
        return JSONResponse(status_code=503, content={"status": "database unavailable"})
    return {"status": "ok"}


# The frontend is served from the same origin, so the SameSite=strict cookies work.
# This must stay last: a mount at "/" catches every path declared after it.
if settings.frontend_dir.is_dir():
    app.mount("/", FrontendFiles(directory=settings.frontend_dir, html=True), name="frontend")
