import uuid
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import CaseOpponent, CourtSession, SessionStatus, Stage, StageStatus
from app.models.matter import Matter

CURRENT_FIRST = (Stage.started_on.is_(None), Stage.started_on.desc(), Stage.created_at.desc())


def current_stage_level() -> Any:
    """The level of the case's current stage (the same one current_stages finds), for a query on Matter."""
    return (select(Stage.level)
            .where(Stage.office_id == Matter.office_id, Stage.case_id == Matter.id,
                   Stage.status == StageStatus.ongoing, Stage.deleted_at.is_(None))
            .order_by(*CURRENT_FIRST).limit(1).correlate(Matter).scalar_subquery())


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
        .order_by(*CURRENT_FIRST)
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


def opponent_names(db: Session, office_id: uuid.UUID, case_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[dict]]:
    ids = list(case_ids)
    result: dict[uuid.UUID, list[dict]] = {i: [] for i in ids}
    if not ids:
        return result
    rows = db.execute(
        select(CaseOpponent.case_id, CaseOpponent.id, CaseOpponent.name)
        .where(CaseOpponent.office_id == office_id, CaseOpponent.case_id.in_(ids), CaseOpponent.deleted_at.is_(None))
        .order_by(CaseOpponent.created_at, CaseOpponent.id)
    ).all()
    for case_id, opponent_id, name in rows:
        result[case_id].append({"id": opponent_id, "name": name})
    return result
