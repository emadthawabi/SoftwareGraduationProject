"""المكتب: the logged-in user's own office. There is no office id in the URL, so no one
can reach another office. Status (active / suspended) is not changed here."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import AuthContext, require_admin, require_password_changed
from app.db.session import get_db
from app.models.office import Office
from app.schemas.office import OfficeOut, OfficeUpdate
from app.services.audit import audit_update, snapshot

router = APIRouter(prefix="/office", tags=["office"])


@router.get("", response_model=OfficeOut)
def get_office(
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return db.get(Office, auth.office_id)


@router.patch("", response_model=OfficeOut)
def update_office(
    body: OfficeUpdate,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    office = db.get(Office, auth.office_id)
    before = snapshot(office)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(office, field, value)
    audit_update(db, auth, office, before)
    db.commit()
    db.refresh(office)
    return office
