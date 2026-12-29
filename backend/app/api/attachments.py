import uuid
from enum import Enum
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import Page, apply_changes, get_or_404, matcher, load_matter, page_params, soft_delete, unprocessable
from app.core.config import settings
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import CourtSession, Judgment
from app.models.client import Client
from app.models.execution import ExecDisbursement, ExecPayment
from app.models.finance import Receipt
from app.models.lists import ListItem, ListKind
from app.models.matter import Matter
from app.models.office import User
from app.models.shared import Attachment, Expense, RequiredItem, Task
from app.schemas.attachment import AttachmentOut, AttachmentRow, AttachmentUpdate
from app.services import storage
from app.services.audit import audit_create, audit_update, snapshot

router = APIRouter(tags=["attachments"])

NOT_FOUND = "Attachment not found"

# Every column that points at an attachment. Deleting an attachment empties them.
LINKS: tuple[tuple[Any, str], ...] = (
    (CourtSession, "minutes_attachment_id"),
    (Judgment, "copy_attachment_id"),
    (RequiredItem, "attachment_id"),
    (Task, "attachment_id"),
    (Expense, "voucher_attachment_id"),
    (Receipt, "receipt_attachment_id"),
    (ExecPayment, "receipt_attachment_id"),
    (ExecDisbursement, "receipt_attachment_id"),
)


class Owner(str, Enum):
    office = "office"
    matters = "matters"
    clients = "clients"
    all = "all"


def visible(auth: AuthContext):
    """Attachments of this office whose owner (file or client, if any) is not deleted."""
    return (
        select(Attachment, ListItem.name, User.name, Matter, Client)
        .outerjoin(ListItem, ListItem.id == Attachment.category_id)
        .outerjoin(User, User.id == Attachment.created_by)
        .outerjoin(Matter, Matter.id == Attachment.matter_id)
        .outerjoin(Client, Client.id == Attachment.client_id)
        .where(
            Attachment.office_id == auth.office_id,
            Attachment.deleted_at.is_(None),
            Attachment.matter_id.is_(None) | Matter.deleted_at.is_(None),
            Attachment.client_id.is_(None) | Client.deleted_at.is_(None),
        )
    )


def row_out(attachment: Attachment, category_name: str | None, uploader: str | None,
            matter: Matter | None, client: Client | None) -> dict[str, Any]:
    data = AttachmentOut.model_validate(attachment).model_dump()
    data.update(category_name=category_name, uploaded_by_name=uploader)
    if matter is not None:
        data.update(matter_type=matter.type, matter_title=matter.title)
    if client is not None:
        data["client_name"] = client.name
    return data


def newest_first(query):
    return query.order_by(Attachment.created_at.desc(), Attachment.id)


def load_attachment(db: Session, auth: AuthContext, attachment_id: uuid.UUID) -> tuple:
    row = db.execute(visible(auth).where(Attachment.id == attachment_id)).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return tuple(row)


def check_category(db: Session, auth: AuthContext, category_id: uuid.UUID | None) -> None:
    if category_id is None:
        return
    found = db.scalar(select(ListItem.id).where(
        ListItem.id == category_id,
        ListItem.office_id == auth.office_id,
        ListItem.kind == ListKind.attachment_category,
        ListItem.deleted_at.is_(None),
    ))
    if found is None:
        raise unprocessable("category_id must be an attachment category of this office")


def storage_left(db: Session, auth: AuthContext) -> int:
    """Bytes the office may still use. Deleted files stay on the disk, so they count."""
    used = db.scalar(select(func.coalesce(func.sum(Attachment.size_bytes), 0))
                     .where(Attachment.office_id == auth.office_id))
    return settings.office_storage_mb * 1024 * 1024 - int(used)


def upload(db: Session, auth: AuthContext, file: UploadFile, matter_id: uuid.UUID | None,
           client_id: uuid.UUID | None, category_id: uuid.UUID | None, name: str | None) -> dict[str, Any]:
    if matter_id is not None and client_id is not None:
        raise unprocessable("An attachment belongs to a file or a client, not both")
    if matter_id is not None:
        load_matter(db, auth, matter_id)
    if client_id is not None:
        get_or_404(db, auth, Client, client_id, "Client not found")
    check_category(db, auth, category_id)
    original = storage.clean_name(file.filename)
    try:
        mime_type = storage.mime_type_of(original)
    except storage.UploadError as error:
        raise HTTPException(error.status_code, error.detail)
    display = storage.clean_name(name) or original
    if not display:
        raise unprocessable("The file needs a name")
    attachment_id = uuid.uuid4()
    try:
        stored = storage.save(file.file, auth.office_id, attachment_id, mime_type, storage_left(db, auth))
    except storage.UploadError as error:
        raise HTTPException(error.status_code, error.detail)
    try:
        attachment = Attachment(
            id=attachment_id, office_id=auth.office_id, matter_id=matter_id, client_id=client_id,
            name=display, mime_type=mime_type, size_bytes=stored.size_bytes,
            storage_key=stored.storage_key, sha256=stored.sha256, category_id=category_id,
            created_by=auth.user_id, updated_by=auth.user_id,
        )
        db.add(attachment)
        audit_create(db, auth, attachment)
        db.commit()
    except Exception:
        db.rollback()
        storage.remove(stored.storage_key)
        raise
    return row_out(*load_attachment(db, auth, attachment_id))


def unlink_everywhere(db: Session, auth: AuthContext, attachment_id: uuid.UUID) -> None:
    for model, field in LINKS:
        column = getattr(model, field)
        for record in db.scalars(select(model).where(
                model.office_id == auth.office_id, model.deleted_at.is_(None), column == attachment_id)):
            before = snapshot(record)
            apply_changes(record, {field: None}, auth)
            audit_update(db, auth, record, before)


UploadFileField = File(..., description="The file (PDF, image, Word, Excel or text; at most max_upload_mb)")


@router.post("/attachments", response_model=AttachmentRow, status_code=status.HTTP_201_CREATED)
def upload_attachment(
    file: UploadFile = UploadFileField,
    matter_id: uuid.UUID | None = Form(default=None),
    client_id: uuid.UUID | None = Form(default=None),
    category_id: uuid.UUID | None = Form(default=None),
    name: str | None = Form(default=None, max_length=255),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return upload(db, auth, file, matter_id, client_id, category_id, name)


@router.get("/attachments", response_model=list[AttachmentRow])
def list_attachments(
    scope: Owner = Owner.all,
    matter_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    page: Page = Depends(page_params),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    query = visible(auth)
    if scope == Owner.office:
        query = query.where(Attachment.matter_id.is_(None), Attachment.client_id.is_(None))
    elif scope == Owner.matters:
        query = query.where(Attachment.matter_id.is_not(None))
    elif scope == Owner.clients:
        query = query.where(Attachment.client_id.is_not(None))
    if matter_id is not None:
        query = query.where(Attachment.matter_id == matter_id)
    if client_id is not None:
        query = query.where(Attachment.client_id == client_id)
    if category_id is not None:
        query = query.where(Attachment.category_id == category_id)
    if page.q:
        query = query.where(matcher(page.q)(Attachment.name))
    query = newest_first(query).limit(page.limit).offset(page.offset)
    return [row_out(*row) for row in db.execute(query).all()]


@router.get("/matters/{matter_id}/attachments", response_model=list[AttachmentOut])
def list_matter_attachments(
    matter_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_matter(db, auth, matter_id)
    return [row_out(*row) for row in db.execute(newest_first(
        visible(auth).where(Attachment.matter_id == matter_id))).all()]


@router.post("/matters/{matter_id}/attachments", response_model=AttachmentOut,
             status_code=status.HTTP_201_CREATED)
def upload_matter_attachment(
    matter_id: uuid.UUID,
    file: UploadFile = UploadFileField,
    category_id: uuid.UUID | None = Form(default=None),
    name: str | None = Form(default=None, max_length=255),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return upload(db, auth, file, matter_id, None, category_id, name)


@router.get("/clients/{client_id}/attachments", response_model=list[AttachmentOut])
def list_client_attachments(
    client_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    get_or_404(db, auth, Client, client_id, "Client not found")
    return [row_out(*row) for row in db.execute(newest_first(
        visible(auth).where(Attachment.client_id == client_id))).all()]


@router.post("/clients/{client_id}/attachments", response_model=AttachmentOut,
             status_code=status.HTTP_201_CREATED)
def upload_client_attachment(
    client_id: uuid.UUID,
    file: UploadFile = UploadFileField,
    category_id: uuid.UUID | None = Form(default=None),
    name: str | None = Form(default=None, max_length=255),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return upload(db, auth, file, None, client_id, category_id, name)


@router.get("/attachments/{attachment_id}", response_model=AttachmentRow)
def get_attachment(
    attachment_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return row_out(*load_attachment(db, auth, attachment_id))


@router.get("/attachments/{attachment_id}/file")
def download_attachment(
    attachment_id: uuid.UUID,
    inline: bool = Query(default=False, description="Open PDFs and images in the browser instead of saving"),
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    attachment = load_attachment(db, auth, attachment_id)[0]
    path = storage.path_of(attachment.storage_key)
    if not path.is_file():
        raise HTTPException(status.HTTP_410_GONE, "The stored file is missing")
    media_type = attachment.mime_type
    if media_type == "text/plain":
        media_type = "text/plain; charset=utf-8"
    show = inline and attachment.mime_type in storage.PREVIEWABLE
    return FileResponse(
        path,
        media_type=media_type,
        filename=storage.download_name(attachment.name, attachment.mime_type),
        content_disposition_type="inline" if show else "attachment",
        # Our own pages may show the file in a frame (PDF preview); other sites may not.
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
                 "X-Frame-Options": "SAMEORIGIN", "Content-Security-Policy": "frame-ancestors 'self'"},
    )


@router.patch("/attachments/{attachment_id}", response_model=AttachmentRow)
def update_attachment(
    attachment_id: uuid.UUID,
    body: AttachmentUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    attachment = load_attachment(db, auth, attachment_id)[0]
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes:
        changes["name"] = storage.clean_name(changes["name"])
        if not changes["name"]:
            raise unprocessable("The file needs a name")
    if changes.get("category_id") is not None and changes["category_id"] != attachment.category_id:
        check_category(db, auth, changes["category_id"])
    before = snapshot(attachment)
    apply_changes(attachment, changes, auth)
    audit_update(db, auth, attachment, before)
    db.commit()
    return row_out(*load_attachment(db, auth, attachment_id))


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attachment(
    attachment_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    attachment = load_attachment(db, auth, attachment_id)[0]
    unlink_everywhere(db, auth, attachment.id)
    soft_delete(db, auth, attachment)
    db.commit()
