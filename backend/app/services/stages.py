import uuid
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import CourtSession, SessionStatus, Stage, StageStatus


def current_stages(db: Session, office_id: uuid.UUID, case_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Stage]:
    ids = list(case_ids)
    if not ids:
        return {}
    rows = db.scalars(
        select(Stage)
        .where(
            Stage.office_id == office_id,
            Stage.case_id.in_(ids),
            Stage.status == StageStatus.ongoing,
            Stage.deleted_at.is_(None),
        )
        .order_by(Stage.started_on.is_(None), Stage.started_on.desc(), Stage.created_at.desc())
    ).all()
    result: dict[uuid.UUID, Stage] = {}
    for stage in rows:
        result.setdefault(stage.case_id, stage)
    return result


def next_sessions(db: Session, office_id: uuid.UUID,
                  case_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    ids = list(case_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(CourtSession, Stage)
        .join(Stage, Stage.id == CourtSession.stage_id)
        .where(
            CourtSession.office_id == office_id,
            Stage.case_id.in_(ids),
            Stage.deleted_at.is_(None),
            CourtSession.deleted_at.is_(None),
            CourtSession.status == SessionStatus.scheduled,
            CourtSession.scheduled_at >= datetime.now(timezone.utc),
        )
        .order_by(CourtSession.scheduled_at, CourtSession.id)
    ).all()
    result: dict[uuid.UUID, dict[str, Any]] = {}
    for session, stage in rows:
        result.setdefault(stage.case_id, {
            "id": session.id,
            "scheduled_at": session.scheduled_at,
            "stage_id": stage.id,
            "court": stage.court,
        })
    return result
