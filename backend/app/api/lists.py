import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import apply_changes, get_or_404, soft_delete
from app.core.security import AuthContext, require_admin, require_password_changed
from app.db.session import get_db
from app.models.lists import ListItem, ListKind
from app.schemas.lists import ListItemCreate, ListItemOut, ListItemUpdate
from app.services.audit import audit_create, audit_update, snapshot

router = APIRouter(prefix="/lists", tags=["lists"])


def ensure_new_name(db: Session, auth: AuthContext, kind: ListKind, name: str,
                    exclude_id: uuid.UUID | None = None) -> None:
    query = select(ListItem.id).where(ListItem.office_id == auth.office_id, ListItem.kind == kind,
                                      ListItem.name == name, ListItem.deleted_at.is_(None))
    if exclude_id is not None:
        query = query.where(ListItem.id != exclude_id)
    if db.scalar(query) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This name is already in the list")


@router.get("", response_model=list[ListItemOut])
def list_items(
    kind: ListKind | None = None,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = select(ListItem).where(ListItem.office_id == auth.office_id, ListItem.deleted_at.is_(None))
    if kind is not None:
        query = query.where(ListItem.kind == kind)
    return db.scalars(query.order_by(ListItem.kind, ListItem.name, ListItem.id)).all()


@router.post("", response_model=ListItemOut, status_code=status.HTTP_201_CREATED)
def create_item(
    body: ListItemCreate,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    ensure_new_name(db, auth, body.kind, body.name)
    item = ListItem(id=uuid.uuid4(), office_id=auth.office_id, created_by=auth.user_id,
                    updated_by=auth.user_id, **body.model_dump())
    db.add(item)
    audit_create(db, auth, item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{item_id}", response_model=ListItemOut)
def rename_item(
    item_id: uuid.UUID,
    body: ListItemUpdate,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    item = get_or_404(db, auth, ListItem, item_id, "List item not found")
    if body.name != item.name:
        ensure_new_name(db, auth, item.kind, body.name, exclude_id=item.id)
    before = snapshot(item)
    apply_changes(item, {"name": body.name} if body.name != item.name else {}, auth)
    audit_update(db, auth, item, before)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, get_or_404(db, auth, ListItem, item_id, "List item not found"))
    db.commit()
