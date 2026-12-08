import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.office import User
from app.models.shared import LawyerRole, MatterClient, MatterLawyer


def principal_clients(db: Session, office_id: uuid.UUID,
                      matter_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict]:
    ids = list(matter_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(MatterClient.matter_id, Client.id, Client.name)
        .join(Client, Client.id == MatterClient.client_id)
        .where(MatterClient.office_id == office_id, MatterClient.matter_id.in_(ids),
               MatterClient.is_principal.is_(True), MatterClient.deleted_at.is_(None),
               Client.deleted_at.is_(None))
    ).all()
    return {matter_id: {"id": cid, "name": name} for matter_id, cid, name in rows}


def principal_lawyers(db: Session, office_id: uuid.UUID,
                      matter_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict]:
    ids = list(matter_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(MatterLawyer.matter_id, User.id, User.name)
        .join(User, User.id == MatterLawyer.user_id)
        .where(MatterLawyer.office_id == office_id, MatterLawyer.matter_id.in_(ids),
               MatterLawyer.role == LawyerRole.principal, MatterLawyer.deleted_at.is_(None))
        .order_by(MatterLawyer.created_at)
    ).all()
    result: dict[uuid.UUID, dict] = {}
    for matter_id, uid, name in rows:
        result.setdefault(matter_id, {"id": uid, "name": name})
    return result


def current_principal_clients(db: Session, office_id: uuid.UUID, matter_id: uuid.UUID) -> list[MatterClient]:
    return list(db.scalars(select(MatterClient).where(
        MatterClient.office_id == office_id, MatterClient.matter_id == matter_id,
        MatterClient.is_principal.is_(True), MatterClient.deleted_at.is_(None),
    )).all())


def current_principal_lawyers(db: Session, office_id: uuid.UUID, matter_id: uuid.UUID) -> list[MatterLawyer]:
    return list(db.scalars(select(MatterLawyer).where(
        MatterLawyer.office_id == office_id, MatterLawyer.matter_id == matter_id,
        MatterLawyer.role == LawyerRole.principal, MatterLawyer.deleted_at.is_(None),
    )).all())
