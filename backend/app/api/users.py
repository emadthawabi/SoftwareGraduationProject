import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import lock_user, revoke_user_sessions
from app.api.common import matcher
from app.core.security import AuthContext, hash_password, require_admin, require_password_changed
from app.db.session import get_db
from app.models.office import Office, User, UserRole
from app.schemas.user import (
    DirectoryUser,
    ResetPasswordIn,
    UserCreate,
    UserOut,
    UserUpdate,
    require_good_password,
)
from app.services.audit import audit_create, audit_update, snapshot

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


def lock_office(db: Session, auth: AuthContext) -> None:
    """One change to who is an admin at a time, so two admins cannot remove each other at once.
    key_share: rows that only point at the office can still be added meanwhile (no deadlock with a login)."""
    db.execute(select(Office.id).where(Office.id == auth.office_id).with_for_update(key_share=True))


def ensure_another_admin(db: Session, user: User) -> None:
    other = db.scalar(select(User.id).where(
        User.office_id == user.office_id,
        User.id != user.id,
        User.role == UserRole.admin,
        User.is_active.is_(True),
        User.deleted_at.is_(None),
    ).limit(1))
    if other is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The office needs at least one active admin")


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
        match = matcher(q.strip())
        query = query.where(or_(match(User.name), match(User.email)))
    return db.scalars(query.order_by(User.name).limit(limit).offset(offset)).all()


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, auth: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    require_good_password(body.temporary_password, body.email, body.name, "temporary_password")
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
    audit_create(db, auth, user)
    db.commit()
    db.refresh(user)
    return user


# Must stay above /{user_id}, or "directory" would be read as a user id.
@router.get("/directory", response_model=list[DirectoryUser])
def user_directory(auth: AuthContext = Depends(require_password_changed), db: Session = Depends(get_db)):
    query = select(User).where(
        User.office_id == auth.office_id,
        User.is_active.is_(True),
        User.deleted_at.is_(None),
    )
    return db.scalars(query.order_by(User.name, User.id)).all()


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
    changes = body.model_dump(exclude_unset=True)
    if "role" in changes:
        lock_office(db, auth)
    user = get_user_or_404(db, auth, user_id)
    if "role" in changes:
        lock_user(db, user.id)
    role_changed = "role" in changes and changes["role"] != user.role
    if user.id == auth.user_id and role_changed:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own role")
    if role_changed and user.role == UserRole.admin:
        ensure_another_admin(db, user)
    before = snapshot(user)
    for field, value in changes.items():
        setattr(user, field, value)
    user.updated_by = auth.user_id
    if role_changed:
        revoke_user_sessions(db, user.id, "admin")
    audit_update(db, auth, user, before)
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/deactivate", response_model=UserOut)
def deactivate_user(user_id: uuid.UUID, auth: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    lock_office(db, auth)
    user = get_user_or_404(db, auth, user_id)
    if user.id == auth.user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate yourself")
    lock_user(db, user.id)
    if user.role == UserRole.admin and user.is_active:
        ensure_another_admin(db, user)
    before = snapshot(user)
    user.is_active = False
    user.updated_by = auth.user_id
    revoke_user_sessions(db, user.id, "admin")
    audit_update(db, auth, user, before)
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/activate", response_model=UserOut)
def activate_user(user_id: uuid.UUID, auth: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    user = get_user_or_404(db, auth, user_id)
    if user.id == auth.user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot activate yourself")
    before = snapshot(user)
    user.is_active = True
    user.failed_login_count = 0
    user.locked_until = None
    user.updated_by = auth.user_id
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
    if user.id == auth.user_id:  # that would skip the current-password check of change-password
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Use change password for your own account")
    require_good_password(body.temporary_password, user.email, user.name, "temporary_password")
    password_hash = hash_password(body.temporary_password)
    lock_user(db, user.id)
    before = snapshot(user)
    user.password_hash = password_hash
    user.must_change_password = True
    user.failed_login_count = 0
    user.locked_until = None
    user.updated_by = auth.user_id
    revoke_user_sessions(db, user.id, "admin")
    audit_update(db, auth, user, before, extra={"password_reset": True})
    db.commit()
    db.refresh(user)
    return user
