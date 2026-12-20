"""البحث العام: the search box at the top of every page.

Each kind uses the same search as its own list page, so results match what the lists find.
Up to per_type results per kind, archived files after active ones. Fewer than 2 characters
finds nothing.
"""
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.cases import search_condition as case_search
from app.api.clients import client_search
from app.api.common import matcher
from app.api.execs import search_condition as exec_search, visible_execs
from app.api.office_files import search_condition as office_search, visible_files
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import Case
from app.models.client import Client
from app.models.finance import Invoice
from app.models.matter import Matter, MatterType
from app.schemas.search import SearchResult, SearchType
from app.services.execs import debtor_names
from app.services.matter_people import principal_clients

router = APIRouter(tags=["search"])

MIN_LENGTH = 2


def joined(*parts: str | None) -> str | None:
    return " · ".join(p for p in parts if p) or None


def newest_active_first(query):
    return query.order_by(Matter.archived_at.is_not(None), Matter.created_at.desc(), Matter.id)


def file_result(type_: SearchType, matter: Matter, subtitle: str | None, **extra: Any) -> dict[str, Any]:
    return {"type": type_, "id": matter.id, "title": matter.title, "subtitle": subtitle,
            "status": matter.status.value, "archived": matter.archived_at is not None, **extra}


def cases(db: Session, auth: AuthContext, q: str, limit: int) -> list[dict]:
    rows = db.scalars(newest_active_first(
        select(Matter).join(Case, Case.id == Matter.id)
        .where(Matter.office_id == auth.office_id, Matter.type == MatterType.case, Matter.deleted_at.is_(None),
               Case.deleted_at.is_(None), case_search(q))
    ).limit(limit)).all()
    clients = principal_clients(db, auth.office_id, [m.id for m in rows])
    return [file_result(SearchType.case, m, joined(m.internal_no, (clients.get(m.id) or {}).get("name")))
            for m in rows]


def clients(db: Session, auth: AuthContext, q: str, limit: int) -> list[dict]:
    rows = db.scalars(
        select(Client).where(Client.office_id == auth.office_id, Client.deleted_at.is_(None), client_search(q))
        .order_by(Client.name, Client.id).limit(limit)
    ).all()
    return [{"type": SearchType.client, "id": c.id, "title": c.name,
             "subtitle": joined(c.phone, c.national_id)} for c in rows]


def enforcement(db: Session, auth: AuthContext, q: str, limit: int) -> list[dict]:
    rows = [tuple(r) for r in db.execute(newest_active_first(
        visible_execs(auth).where(exec_search(q))).limit(limit)).all()]
    ids = [m.id for m, _ in rows]
    clients, debtors = principal_clients(db, auth.office_id, ids), debtor_names(db, auth.office_id, ids)
    results = []
    for matter, detail in rows:
        client = (clients.get(matter.id) or {}).get("name")
        debtor = debtors[matter.id][0]["name"] if debtors[matter.id] else None
        parties = f"{client} ضد {debtor}" if client and debtor else (client or debtor)
        results.append(file_result(SearchType.enforcement, matter, joined(detail.exec_no, parties)))
    return results


def office_files(db: Session, auth: AuthContext, q: str, limit: int) -> list[dict]:
    rows = [tuple(r) for r in db.execute(newest_active_first(
        visible_files(auth).where(office_search(q))).limit(limit)).all()]
    clients = principal_clients(db, auth.office_id, [row[0].id for row in rows])
    return [file_result(SearchType.office, matter, joined(ofile.classification,
                                                          (clients.get(matter.id) or {}).get("name")),
                        kind=ofile.kind.value)
            for matter, ofile, _, _ in rows]


def invoices(db: Session, auth: AuthContext, q: str, limit: int) -> list[dict]:
    rows = db.execute(
        select(Invoice, Client.name, Matter.title)
        .join(Client, Client.id == Invoice.client_id).join(Matter, Matter.id == Invoice.matter_id)
        .where(Invoice.office_id == auth.office_id, Invoice.deleted_at.is_(None), Matter.deleted_at.is_(None),
               matcher(q)(Invoice.number))
        .order_by(Invoice.created_at.desc(), Invoice.id).limit(limit)
    ).all()
    return [{"type": SearchType.invoice, "id": invoice.id, "title": invoice.number,
             "subtitle": joined(client_name, matter_title), "status": invoice.status.value}
            for invoice, client_name, matter_title in rows]


@router.get("/search", response_model=list[SearchResult])
def search(
    q: str = Query(default="", max_length=200),
    per_type: int = Query(default=5, ge=1, le=20),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    q = q.strip()
    if len(q) < MIN_LENGTH:
        return []
    return [result for finder in (cases, clients, enforcement, office_files, invoices)
            for result in finder(db, auth, q, per_type)]
