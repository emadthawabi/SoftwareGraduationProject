import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import Page, apply_changes, get_or_404, matcher, page_params, soft_delete
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.client import Client
from app.models.finance import Invoice, InvoiceStatus
from app.models.matter import Matter, MatterType
from app.models.shared import MatterClient
from app.schemas.client import ClientCreate, ClientOut, ClientRow, ClientUpdate
from app.services import money_locks
from app.services.audit import audit_create, audit_update, snapshot
from app.services.execs import ZERO, money
from app.services.finance import invoice_paid_expr, invoice_total_expr

router = APIRouter(prefix="/clients", tags=["clients"])


def client_search(q: str):
    match = matcher(q)
    return or_(match(Client.name), match(Client.national_id), match(Client.phone), match(Client.email))


def client_totals(db: Session, auth: AuthContext, ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    """Cases, agreed fees and unpaid invoices of each client, with two queries for the whole page."""
    totals = {i: {"cases": 0, "agreed_fees": money(ZERO), "invoice_due": money(ZERO)} for i in ids}
    if not ids:
        return totals
    links = db.execute(
        select(MatterClient.client_id, Matter.type, Matter.agreed_fee, Matter.archived_at)
        .join(Matter, Matter.id == MatterClient.matter_id)
        .where(MatterClient.office_id == auth.office_id, MatterClient.client_id.in_(ids),
               MatterClient.deleted_at.is_(None), Matter.deleted_at.is_(None))
    ).all()
    for client_id, matter_type, agreed_fee, archived_at in links:
        row = totals[client_id]
        if matter_type == MatterType.case and archived_at is None:
            row["cases"] += 1
        if agreed_fee is not None:
            row["agreed_fees"] = money(row["agreed_fees"] + money(agreed_fee))
    invoices = db.execute(
        select(Invoice.client_id, invoice_total_expr(), invoice_paid_expr())
        .select_from(Invoice).join(Matter, Matter.id == Invoice.matter_id)
        .where(Invoice.office_id == auth.office_id, Invoice.deleted_at.is_(None), Matter.deleted_at.is_(None),
               Invoice.status == InvoiceStatus.issued, Invoice.client_id.in_(ids))
    ).all()
    for client_id, total, paid in invoices:
        row = totals[client_id]
        row["invoice_due"] = money(row["invoice_due"] + max(ZERO, money(total) - money(paid)))
    return totals


@router.get("", response_model=list[ClientRow])
def list_clients(
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = select(Client).where(Client.office_id == auth.office_id, Client.deleted_at.is_(None))
    if page.q:
        query = query.where(client_search(page.q))
    query = query.order_by(Client.name, Client.id).limit(page.limit).offset(page.offset)
    rows = db.scalars(query).all()
    totals = client_totals(db, auth, [c.id for c in rows])
    return [{**ClientOut.model_validate(c).model_dump(), **totals[c.id]} for c in rows]


@router.post("", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(
    body: ClientCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    client = Client(office_id=auth.office_id, created_by=auth.user_id, updated_by=auth.user_id,
                    **body.model_dump())
    db.add(client)
    audit_create(db, auth, client)
    db.commit()
    db.refresh(client)
    return client


@router.get("/{client_id}", response_model=ClientOut)
def get_client(
    client_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return get_or_404(db, auth, Client, client_id, "Client not found")


@router.patch("/{client_id}", response_model=ClientOut)
def update_client(
    client_id: uuid.UUID,
    body: ClientUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    client = get_or_404(db, auth, Client, client_id, "Client not found")
    before = snapshot(client)
    apply_changes(client, body.model_dump(exclude_unset=True), auth)
    audit_update(db, auth, client, before)
    db.commit()
    db.refresh(client)
    return client


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_client(
    client_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    money_locks.lock_client(db, auth, client_id)
    client = get_or_404(db, auth, Client, client_id, "Client not found")
    linked = db.scalar(
        select(MatterClient.id)
        .join(Matter, Matter.id == MatterClient.matter_id)
        .where(MatterClient.office_id == auth.office_id, MatterClient.client_id == client.id,
               MatterClient.deleted_at.is_(None), Matter.deleted_at.is_(None))
    )
    if linked is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Client is linked to a file; unlink it first")
    money_locks.refuse_client_delete_with_money(db, auth, client.id)
    soft_delete(db, auth, client)
    db.commit()
