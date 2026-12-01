import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import revoke_user_sessions
from app.core.security import AuthContext, hash_password, require_admin
from app.db.session import get_db
from app.models.audit import AuditAction
from app.models.office import User
from app.schemas.user import ResetPasswordIn, UserCreate, UserOut, UserUpdate
from app.services.audit import snapshot, write_audit

router = APIRouter(prefix="/users", tags=["users"])


def get_user_or_404(db: Session, auth: AuthContext, user_id: uuid.UUID) -> User:
    user = db.scalar(select(User).where(
        User.id == user_id,
        User.office_id == auth.office_id,
        User.deleted_at.is_(None),
    ))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


def audit_update(db: Session, auth: AuthContext, user: User, before: dict) -> None:
    write_audit(db, office_id=auth.office_id, user_id=auth.user_id, table_name="users", record_id=user.id,
                action=AuditAction.update, before=before, after=snapshot(user))


@router.get("", response_model=list[UserOut])
def list_users(
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = select(User).where(User.office_id == auth.office_id, User.deleted_at.is_(None))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(User.name.ilike(pattern), User.email.ilike(pattern)))
    return db.scalars(query.order_by(User.name).limit(limit).offset(offset)).all()


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, auth: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(User.email == body.email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already in use")
    user = User(
        office_id=auth.office_id,
        name=body.name,
        email=body.email,
        phone=body.phone,
        role=body.role,
        license_no=body.license_no,
        password_hash=hash_password(body.temporary_password),
        must_change_password=True,
        created_by=auth.user_id,
        updated_by=auth.user_id,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already in use")
    write_audit(db, office_id=auth.office_id, user_id=auth.user_id, table_name="users", record_id=user.id,
                action=AuditAction.create, after=snapshot(user))
    db.commit()
    db.refresh(user)
    return user


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, auth: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    return get_user_or_404(db, auth, user_id)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = get_user_or_404(db, auth, user_id)
    changes = body.model_dump(exclude_unset=True)
    if user.id == auth.user_id and "role" in changes and changes["role"] != user.role:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own role")
    before = snapshot(user)
    for field, value in changes.items():
        setattr(user, field, value)
    user.updated_by = auth.user_id
    db.flush()
    audit_update(db, auth, user, before)
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/deactivate", response_model=UserOut)
def deactivate_user(user_id: uuid.UUID, auth: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    user = get_user_or_404(db, auth, user_id)
    if user.id == auth.user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate yourself")
    before = snapshot(user)
    user.is_active = False
    user.updated_by = auth.user_id
    revoke_user_sessions(db, user.id)
    db.flush()
    audit_update(db, auth, user, before)
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/activate", response_model=UserOut)
def activate_user(user_id: uuid.UUID, auth: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    user = get_user_or_404(db, auth, user_id)
    before = snapshot(user)
    user.is_active = True
    user.failed_login_count = 0
    user.locked_until = None
    user.updated_by = auth.user_id
    db.flush()
    audit_update(db, auth, user, before)
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/reset-password", response_model=UserOut)
def reset_password(
    user_id: uuid.UUID,
    body: ResetPasswordIn,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = get_user_or_404(db, auth, user_id)
    before = snapshot(user)
    user.password_hash = hash_password(body.temporary_password)
    user.must_change_password = True
    user.failed_login_count = 0
    user.locked_until = None
    user.updated_by = auth.user_id
    revoke_user_sessions(db, user.id)
    db.flush()
    audit_update(db, auth, user, before)
    db.commit()
    db.refresh(user)
    return user
