import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import Page, apply_changes, get_or_404, like, page_params, soft_delete
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.client import Client
from app.models.matter import Matter
from app.models.shared import MatterClient
from app.schemas.client import ClientCreate, ClientOut, ClientUpdate
from app.services.audit import audit_create, audit_update, snapshot

router = APIRouter(prefix="/clients", tags=["clients"])


@router.get("", response_model=list[ClientOut])
def list_clients(
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = select(Client).where(Client.office_id == auth.office_id, Client.deleted_at.is_(None))
    if page.q:
        pattern = like(page.q)
        query = query.where(or_(
            Client.name.ilike(pattern, escape="\\"),
            Client.national_id.ilike(pattern, escape="\\"),
            Client.phone.ilike(pattern, escape="\\"),
        ))
    query = query.order_by(Client.name, Client.id).limit(page.limit).offset(page.offset)
    return db.scalars(query).all()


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
    client = get_or_404(db, auth, Client, client_id, "Client not found")
    linked = db.scalar(
        select(MatterClient.id)
        .join(Matter, Matter.id == MatterClient.matter_id)
        .where(MatterClient.client_id == client.id, MatterClient.deleted_at.is_(None), Matter.deleted_at.is_(None))
    )
    if linked is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Client is linked to a file; unlink it first")
    soft_delete(db, auth, client)
    db.commit()
