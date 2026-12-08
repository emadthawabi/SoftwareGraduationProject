import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import Stage, StageStatus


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
