"""The platform: who runs it, who asked for a trial, and what the owner did.

These tables are apart from the offices' tables (their own metadata), because no office user may ever
see them: the web app's database role has no rights on them, except to add a trial request.

Tables in this file:
    platform_owners    أصحاب المنصة
    platform_sessions  جلسات دخولهم
    trial_requests     طلبات التجربة
    platform_log       سجل المنصة
"""
import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, MetaData, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.base import NAMING_CONVENTION, JsonB, text_enum


class PlatformBase(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Owner(PlatformBase):
    """Made only from the command line: python -m app.cli create-owner."""
    __tablename__ = "platform_owners"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    code_secret: Mapped[str] = mapped_column(String(64))             # shared with the phone app
    last_code_step: Mapped[int] = mapped_column(BigInteger, default=0)  # a code works once
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OwnerSession(PlatformBase):
    __tablename__ = "platform_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("platform_owners.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrialStatus(str, enum.Enum):
    new = "new"
    accepted = "accepted"
    rejected = "rejected"


class TrialRequest(PlatformBase):
    __tablename__ = "trial_requests"
    __table_args__ = (Index("ix_trial_requests_status_created_at", "status", "created_at"),)

    # No defaults made by the database: the web app may add a row, but not read it back.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    office_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(50))
    city: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    team_size: Mapped[str] = mapped_column(String(10))
    status: Mapped[TrialStatus] = mapped_column(text_enum(TrialStatus), default=TrialStatus.new)
    note: Mapped[str | None] = mapped_column(Text)                   # the owner's own note
    office_id: Mapped[uuid.UUID | None] = mapped_column()            # the office made from it
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlatformLog(PlatformBase):
    """What an owner did. Rows are only added."""
    __tablename__ = "platform_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platform_owners.id"))
    action: Mapped[str] = mapped_column(String(40))
    office_id: Mapped[uuid.UUID | None] = mapped_column()
    details: Mapped[dict[str, Any] | None] = mapped_column(JsonB)
