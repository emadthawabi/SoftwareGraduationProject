from fastapi import FastAPI

from app.api import (
    attachments,
    auth,
    cases,
    clients,
    deadlines,
    exec_money,
    execs,
    expenses,
    fee_installments,
    invoices,
    lists,
    matter_items,
    matter_people,
    office_files,
    sessions,
    stages,
    users,
)

app = FastAPI(title="Legal Office API")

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


@app.get("/api/health")
def health():
    return {"status": "ok"}
