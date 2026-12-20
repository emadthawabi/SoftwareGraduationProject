from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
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
    office,
    office_files,
    receipts,
    search,
    sessions,
    stages,
    users,
)

app = FastAPI(title="Legal Office API")

RULE_PREFIX = "rule: "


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


@app.get("/api/health")
def health():
    return {"status": "ok"}
