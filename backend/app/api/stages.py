import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.cases import load_case
from app.api.common import apply_changes, get_or_404, soft_delete, unprocessable
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.case import CaseOpponent, Stage
from app.schemas.stage import (
    OpponentCreate,
    OpponentOut,
    OpponentUpdate,
    StageCreate,
    StageOut,
    StageUpdate,
)
from app.services.audit import audit_create, audit_update, snapshot

router = APIRouter(tags=["stages"])


def load_opponent(db: Session, auth: AuthContext, opponent_id: uuid.UUID) -> CaseOpponent:
    opponent = get_or_404(db, auth, CaseOpponent, opponent_id, "Opponent not found")
    load_case(db, auth, opponent.case_id)
    return opponent


def load_stage(db: Session, auth: AuthContext, stage_id: uuid.UUID) -> Stage:
    stage = get_or_404(db, auth, Stage, stage_id, "Stage not found")
    load_case(db, auth, stage.case_id)
    return stage


def check_stage(db: Session, auth: AuthContext, stage: Stage) -> None:
    if stage.started_on and stage.ended_on and stage.ended_on < stage.started_on:
        raise unprocessable("ended_on cannot be before started_on")
    if stage.previous_stage_id is None:
        return
    if stage.previous_stage_id == stage.id:
        raise unprocessable("A stage cannot follow itself")
    previous = db.scalar(select(Stage.id).where(
        Stage.id == stage.previous_stage_id,
        Stage.case_id == stage.case_id,
        Stage.office_id == auth.office_id,
        Stage.deleted_at.is_(None),
    ))
    if previous is None:
        raise unprocessable("previous_stage_id must be a stage of the same case")


@router.get("/cases/{case_id}/opponents", response_model=list[OpponentOut])
def list_opponents(
    case_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_case(db, auth, case_id)
    return db.scalars(
        select(CaseOpponent)
        .where(CaseOpponent.case_id == case_id, CaseOpponent.office_id == auth.office_id,
               CaseOpponent.deleted_at.is_(None))
        .order_by(CaseOpponent.name, CaseOpponent.id)
    ).all()


@router.post("/cases/{case_id}/opponents", response_model=OpponentOut, status_code=status.HTTP_201_CREATED)
def create_opponent(
    case_id: uuid.UUID,
    body: OpponentCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_case(db, auth, case_id)
    opponent = CaseOpponent(case_id=case_id, office_id=auth.office_id, created_by=auth.user_id,
                            updated_by=auth.user_id, **body.model_dump())
    db.add(opponent)
    audit_create(db, auth, opponent)
    db.commit()
    db.refresh(opponent)
    return opponent


@router.patch("/opponents/{opponent_id}", response_model=OpponentOut)
def update_opponent(
    opponent_id: uuid.UUID,
    body: OpponentUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    opponent = load_opponent(db, auth, opponent_id)
    before = snapshot(opponent)
    apply_changes(opponent, body.model_dump(exclude_unset=True), auth)
    audit_update(db, auth, opponent, before)
    db.commit()
    db.refresh(opponent)
    return opponent


@router.delete("/opponents/{opponent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_opponent(
    opponent_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_opponent(db, auth, opponent_id))
    db.commit()


@router.get("/cases/{case_id}/stages", response_model=list[StageOut])
def list_stages(
    case_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_case(db, auth, case_id)
    return db.scalars(
        select(Stage)
        .where(Stage.case_id == case_id, Stage.office_id == auth.office_id, Stage.deleted_at.is_(None))
        .order_by(Stage.started_on.is_(None), Stage.started_on, Stage.created_at, Stage.id)
    ).all()


@router.post("/cases/{case_id}/stages", response_model=StageOut, status_code=status.HTTP_201_CREATED)
def create_stage(
    case_id: uuid.UUID,
    body: StageCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_case(db, auth, case_id)
    stage = Stage(id=uuid.uuid4(), case_id=case_id, office_id=auth.office_id, created_by=auth.user_id,
                  updated_by=auth.user_id, **body.model_dump())
    check_stage(db, auth, stage)
    db.add(stage)
    audit_create(db, auth, stage)
    db.commit()
    db.refresh(stage)
    return stage


@router.get("/stages/{stage_id}", response_model=StageOut)
def get_stage(
    stage_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_stage(db, auth, stage_id)


@router.patch("/stages/{stage_id}", response_model=StageOut)
def update_stage(
    stage_id: uuid.UUID,
    body: StageUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    stage = load_stage(db, auth, stage_id)
    before = snapshot(stage)
    # the checks query the database; without this SQLAlchemy would write the unchecked ids first (a 500)
    with db.no_autoflush:
        apply_changes(stage, body.model_dump(exclude_unset=True), auth)
        check_stage(db, auth, stage)
    audit_update(db, auth, stage, before)
    db.commit()
    db.refresh(stage)
    return stage


@router.delete("/stages/{stage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_stage(
    stage_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_stage(db, auth, stage_id))
    db.commit()
