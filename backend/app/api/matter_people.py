import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import check_lawyer, get_or_404, load_matter, soft_delete, unprocessable
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.client import Client
from app.models.matter import Matter
from app.models.office import User
from app.models.shared import LawyerRole, MatterClient, MatterLawyer
from app.schemas.matter_people import (
    ClientMatterOut,
    MatterClientCreate,
    MatterClientOut,
    MatterLawyerCreate,
    MatterLawyerOut,
    MatterLawyerUpdate,
)
from app.services import money_locks
from app.services.audit import audit_create, audit_update, snapshot
from app.services.matter_people import current_principal_clients, current_principal_lawyers

router = APIRouter(tags=["matter people"])


def check_client(db: Session, auth: AuthContext, client_id: uuid.UUID) -> Client:
    client = db.scalar(select(Client).where(
        Client.id == client_id, Client.office_id == auth.office_id, Client.deleted_at.is_(None)))
    if client is None:
        raise unprocessable("client_id must be a client of this office")
    return client


def check_file_client(db: Session, auth: AuthContext, matter_id: uuid.UUID, client_id: uuid.UUID) -> None:
    """The client must be linked to the file (and not deleted)."""
    found = db.scalar(select(MatterClient.id).join(Client, Client.id == MatterClient.client_id).where(
        MatterClient.matter_id == matter_id, MatterClient.client_id == client_id,
        MatterClient.office_id == auth.office_id, MatterClient.deleted_at.is_(None),
        Client.deleted_at.is_(None)))
    if found is None:
        raise unprocessable("client_id must be a client of this file")


def default_client(db: Session, auth: AuthContext, matter_id: uuid.UUID) -> uuid.UUID:
    """The file's principal client, used when no client is given."""
    principals = current_principal_clients(db, auth.office_id, matter_id)
    if not principals:
        raise unprocessable("client_id is required: the file has no principal client")
    return principals[0].client_id


def set_field(db: Session, auth: AuthContext, obj: Any, field: str, value: Any) -> None:
    before = snapshot(obj)
    setattr(obj, field, value)
    obj.updated_by = auth.user_id
    audit_update(db, auth, obj, before)


def find_link(db: Session, auth: AuthContext, model: Any, matter_id: uuid.UUID,
              column: Any, value: uuid.UUID) -> Any:
    return db.scalar(select(model).where(
        model.office_id == auth.office_id, model.matter_id == matter_id, column == value))


def active_link(db: Session, auth: AuthContext, model: Any, matter_id: uuid.UUID,
                column: Any, value: uuid.UUID, detail: str) -> Any:
    link = find_link(db, auth, model, matter_id, column, value)
    if link is None or link.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail)
    return link


def restore_or_create(db: Session, auth: AuthContext, existing: Any, model: Any, values: dict[str, Any]) -> Any:
    if existing is not None:
        before = snapshot(existing)
        existing.deleted_at = None
        for field, value in values.items():
            setattr(existing, field, value)
        existing.updated_by = auth.user_id
        audit_update(db, auth, existing, before)
        return existing
    link = model(office_id=auth.office_id, created_by=auth.user_id, updated_by=auth.user_id, **values)
    db.add(link)
    audit_create(db, auth, link)
    return link


def make_principal_client(db: Session, auth: AuthContext, matter_id: uuid.UUID, link: MatterClient) -> None:
    for other in current_principal_clients(db, auth.office_id, matter_id):
        if other.id != link.id:
            set_field(db, auth, other, "is_principal", False)
    db.flush()
    if not link.is_principal:
        set_field(db, auth, link, "is_principal", True)


def link_client(db: Session, auth: AuthContext, matter_id: uuid.UUID, client_id: uuid.UUID,
                is_principal: bool) -> MatterClient:
    check_client(db, auth, client_id)
    existing = find_link(db, auth, MatterClient, matter_id, MatterClient.client_id, client_id)
    if existing is not None and existing.deleted_at is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Client already linked to this file")
    link = restore_or_create(db, auth, existing, MatterClient,
                             {"matter_id": matter_id, "client_id": client_id, "is_principal": False})
    if is_principal:
        make_principal_client(db, auth, matter_id, link)
    return link


def make_principal_lawyer(db: Session, auth: AuthContext, matter_id: uuid.UUID, link: MatterLawyer) -> None:
    for other in current_principal_lawyers(db, auth.office_id, matter_id):
        if other.id != link.id:
            set_field(db, auth, other, "role", LawyerRole.assistant)
    db.flush()
    if link.role != LawyerRole.principal:
        set_field(db, auth, link, "role", LawyerRole.principal)


def link_lawyer(db: Session, auth: AuthContext, matter_id: uuid.UUID, user_id: uuid.UUID,
                role: LawyerRole) -> MatterLawyer:
    check_lawyer(db, auth, user_id, "user_id")
    existing = find_link(db, auth, MatterLawyer, matter_id, MatterLawyer.user_id, user_id)
    if existing is not None and existing.deleted_at is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Lawyer already linked to this file")
    link = restore_or_create(db, auth, existing, MatterLawyer,
                             {"matter_id": matter_id, "user_id": user_id, "role": LawyerRole.assistant})
    if role == LawyerRole.principal:
        make_principal_lawyer(db, auth, matter_id, link)
    return link


def client_link_out(db: Session, link: MatterClient) -> dict[str, Any]:
    name = db.scalar(select(Client.name).where(Client.id == link.client_id))
    return {"id": link.id, "client_id": link.client_id, "client_name": name,
            "is_principal": link.is_principal, "created_at": link.created_at}


def lawyer_link_out(db: Session, link: MatterLawyer) -> dict[str, Any]:
    name = db.scalar(select(User.name).where(User.id == link.user_id))
    return {"id": link.id, "user_id": link.user_id, "user_name": name,
            "role": link.role, "created_at": link.created_at}


@router.get("/matters/{matter_id}/clients", response_model=list[MatterClientOut])
def list_matter_clients(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    rows = db.execute(
        select(MatterClient, Client.name)
        .join(Client, Client.id == MatterClient.client_id)
        .where(MatterClient.office_id == auth.office_id, MatterClient.matter_id == matter_id,
               MatterClient.deleted_at.is_(None))
        .order_by(MatterClient.is_principal.desc(), Client.name, MatterClient.id)
    ).all()
    return [{"id": link.id, "client_id": link.client_id, "client_name": name,
             "is_principal": link.is_principal, "created_at": link.created_at} for link, name in rows]


@router.post("/matters/{matter_id}/clients", response_model=MatterClientOut, status_code=status.HTTP_201_CREATED)
def add_matter_client(
    matter_id: uuid.UUID,
    body: MatterClientCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    link = link_client(db, auth, matter_id, body.client_id, body.is_principal)
    db.commit()
    db.refresh(link)
    return client_link_out(db, link)


@router.post("/matters/{matter_id}/clients/{client_id}/principal", response_model=MatterClientOut)
def set_principal_client(
    matter_id: uuid.UUID,
    client_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    link = active_link(db, auth, MatterClient, matter_id, MatterClient.client_id, client_id,
                       "Client not linked to this file")
    make_principal_client(db, auth, matter_id, link)
    db.commit()
    db.refresh(link)
    return client_link_out(db, link)


@router.delete("/matters/{matter_id}/clients/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_matter_client(
    matter_id: uuid.UUID,
    client_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    money_locks.lock_matters(db, auth, [matter_id])
    load_matter(db, auth, matter_id)
    link = active_link(db, auth, MatterClient, matter_id, MatterClient.client_id, client_id,
                       "Client not linked to this file")
    money_locks.refuse_unlink_with_money(db, auth, matter_id, client_id)
    soft_delete(db, auth, link)
    db.commit()


@router.get("/matters/{matter_id}/lawyers", response_model=list[MatterLawyerOut])
def list_matter_lawyers(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    rows = db.execute(
        select(MatterLawyer, User.name)
        .join(User, User.id == MatterLawyer.user_id)
        .where(MatterLawyer.office_id == auth.office_id, MatterLawyer.matter_id == matter_id,
               MatterLawyer.deleted_at.is_(None))
        .order_by((MatterLawyer.role == LawyerRole.principal).desc(), User.name, MatterLawyer.id)
    ).all()
    return [{"id": link.id, "user_id": link.user_id, "user_name": name,
             "role": link.role, "created_at": link.created_at} for link, name in rows]


@router.post("/matters/{matter_id}/lawyers", response_model=MatterLawyerOut, status_code=status.HTTP_201_CREATED)
def add_matter_lawyer(
    matter_id: uuid.UUID,
    body: MatterLawyerCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    link = link_lawyer(db, auth, matter_id, body.user_id, body.role)
    db.commit()
    db.refresh(link)
    return lawyer_link_out(db, link)


@router.patch("/matters/{matter_id}/lawyers/{user_id}", response_model=MatterLawyerOut)
def update_matter_lawyer(
    matter_id: uuid.UUID,
    user_id: uuid.UUID,
    body: MatterLawyerUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    link = active_link(db, auth, MatterLawyer, matter_id, MatterLawyer.user_id, user_id,
                       "Lawyer not linked to this file")
    if body.role == LawyerRole.principal:
        make_principal_lawyer(db, auth, matter_id, link)
    elif link.role != body.role:
        set_field(db, auth, link, "role", body.role)
    db.commit()
    db.refresh(link)
    return lawyer_link_out(db, link)


@router.delete("/matters/{matter_id}/lawyers/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_matter_lawyer(
    matter_id: uuid.UUID,
    user_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    link = active_link(db, auth, MatterLawyer, matter_id, MatterLawyer.user_id, user_id,
                       "Lawyer not linked to this file")
    soft_delete(db, auth, link)
    db.commit()


@router.get("/clients/{client_id}/matters", response_model=list[ClientMatterOut])
def list_client_matters(
    client_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    get_or_404(db, auth, Client, client_id, "Client not found")
    rows = db.execute(
        select(Matter, MatterClient.is_principal)
        .join(MatterClient, MatterClient.matter_id == Matter.id)
        .where(MatterClient.office_id == auth.office_id, MatterClient.client_id == client_id,
               MatterClient.deleted_at.is_(None), Matter.deleted_at.is_(None))
        .order_by(Matter.created_at.desc(), Matter.id)
    ).all()
    return [{"id": m.id, "type": m.type, "title": m.title, "internal_no": m.internal_no,
             "status": m.status, "archived_at": m.archived_at, "is_principal": principal}
            for m, principal in rows]
