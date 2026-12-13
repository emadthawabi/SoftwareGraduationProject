"""Money in an enforcement file: payments collected (دفعات) and handovers to the client (تسليم)."""
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import (
    apply_changes,
    check_attachment,
    check_lawyer,
    get_or_404,
    office_today,
    soft_delete,
    unprocessable,
)
from app.api.execs import load_exec
from app.core.security import AuthContext, require_password_changed
from app.db.session import get_db
from app.models.client import Client
from app.models.execution import ExecDisbursement, ExecPayment
from app.models.office import User
from app.models.shared import MatterClient
from app.schemas.execs import (
    DisbursementCreate,
    DisbursementOut,
    DisbursementUpdate,
    PaymentCreate,
    PaymentOut,
    PaymentUpdate,
)
from app.services.audit import audit_create, audit_update, snapshot
from app.services.execs import money_totals
from app.services.matter_people import current_principal_clients

router = APIRouter(tags=["enforcement money"])


def totals(db: Session, auth: AuthContext, exec_id: uuid.UUID) -> dict:
    db.flush()
    return money_totals(db, auth.office_id, [exec_id])[exec_id]


def check_not_below_handed_over(db: Session, auth: AuthContext, exec_id: uuid.UUID) -> None:
    """Payments may not drop below what was already handed to the client."""
    t = totals(db, auth, exec_id)
    if t["collected"] < t["handed_over"]:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Collected would fall below the {t['handed_over']} already handed over; fix the handovers first",
        )


def check_handover_covered(db: Session, auth: AuthContext, exec_id: uuid.UUID) -> None:
    """Handovers may not exceed what was collected."""
    t = totals(db, auth, exec_id)
    if t["handed_over"] > t["collected"]:
        raise unprocessable(f"Handed over cannot exceed collected ({t['collected']})")


def load_child(db: Session, auth: AuthContext, model: Any, item_id: uuid.UUID, detail: str) -> Any:
    item = get_or_404(db, auth, model, item_id, detail)
    load_exec(db, auth, item.exec_id)
    return item


def save(db: Session, item: Any) -> Any:
    db.commit()
    db.refresh(item)
    return item


# ----- payments collected from the debtor -----

@router.get("/execs/{exec_id}/payments", response_model=list[PaymentOut])
def list_payments(
    exec_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_exec(db, auth, exec_id)
    return db.scalars(
        select(ExecPayment)
        .where(ExecPayment.exec_id == exec_id, ExecPayment.office_id == auth.office_id,
               ExecPayment.deleted_at.is_(None))
        .order_by(ExecPayment.paid_on, ExecPayment.created_at, ExecPayment.id)
    ).all()


@router.post("/execs/{exec_id}/payments", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def create_payment(
    exec_id: uuid.UUID,
    body: PaymentCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_exec(db, auth, exec_id)
    data = body.model_dump()
    data["paid_on"] = data["paid_on"] or office_today()
    check_attachment(db, auth, data["receipt_attachment_id"], exec_id, "receipt_attachment_id")
    payment = ExecPayment(id=uuid.uuid4(), exec_id=exec_id, office_id=auth.office_id,
                          created_by=auth.user_id, updated_by=auth.user_id, **data)
    db.add(payment)
    audit_create(db, auth, payment)
    return save(db, payment)


@router.get("/exec-payments/{payment_id}", response_model=PaymentOut)
def get_payment(
    payment_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return load_child(db, auth, ExecPayment, payment_id, "Payment not found")


@router.patch("/exec-payments/{payment_id}", response_model=PaymentOut)
def update_payment(
    payment_id: uuid.UUID,
    body: PaymentUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    payment = load_child(db, auth, ExecPayment, payment_id, "Payment not found")
    changes = body.model_dump(exclude_unset=True)
    if "receipt_attachment_id" in changes:
        check_attachment(db, auth, changes["receipt_attachment_id"], payment.exec_id, "receipt_attachment_id")
    before = snapshot(payment)
    apply_changes(payment, changes, auth)
    if "amount" in changes:
        check_not_below_handed_over(db, auth, payment.exec_id)
    audit_update(db, auth, payment, before)
    return save(db, payment)


@router.delete("/exec-payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_payment(
    payment_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    payment = load_child(db, auth, ExecPayment, payment_id, "Payment not found")
    soft_delete(db, auth, payment)
    check_not_below_handed_over(db, auth, payment.exec_id)
    db.commit()


# ----- handovers to the client -----

def check_beneficiary(db: Session, auth: AuthContext, exec_id: uuid.UUID, client_id: uuid.UUID) -> None:
    found = db.scalar(select(MatterClient.id).join(Client, Client.id == MatterClient.client_id).where(
        MatterClient.matter_id == exec_id, MatterClient.client_id == client_id,
        MatterClient.office_id == auth.office_id, MatterClient.deleted_at.is_(None),
        Client.deleted_at.is_(None)))
    if found is None:
        raise unprocessable("client_id must be a client of this file")


def disbursement_out(db: Session, item: ExecDisbursement) -> dict[str, Any]:
    data = DisbursementOut.model_validate(item).model_dump()
    data["client_name"] = db.scalar(select(Client.name).where(Client.id == item.client_id))
    if item.handled_by_id is not None:
        data["handled_by_name"] = db.scalar(select(User.name).where(User.id == item.handled_by_id))
    return data


@router.get("/execs/{exec_id}/disbursements", response_model=list[DisbursementOut])
def list_disbursements(
    exec_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_exec(db, auth, exec_id)
    items = db.scalars(
        select(ExecDisbursement)
        .where(ExecDisbursement.exec_id == exec_id, ExecDisbursement.office_id == auth.office_id,
               ExecDisbursement.deleted_at.is_(None))
        .order_by(ExecDisbursement.handed_on, ExecDisbursement.created_at, ExecDisbursement.id)
    ).all()
    return [disbursement_out(db, item) for item in items]


@router.post("/execs/{exec_id}/disbursements", response_model=DisbursementOut,
             status_code=status.HTTP_201_CREATED)
def create_disbursement(
    exec_id: uuid.UUID,
    body: DisbursementCreate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    load_exec(db, auth, exec_id)
    data = body.model_dump()
    if data["client_id"] is None:
        principals = current_principal_clients(db, auth.office_id, exec_id)
        if not principals:
            raise unprocessable("client_id is required: the file has no principal client")
        data["client_id"] = principals[0].client_id
    check_beneficiary(db, auth, exec_id, data["client_id"])
    if data["handled_by_id"] is None:
        data["handled_by_id"] = auth.user_id
    else:
        check_lawyer(db, auth, data["handled_by_id"], "handled_by_id")
    check_attachment(db, auth, data["receipt_attachment_id"], exec_id, "receipt_attachment_id")
    data["handed_on"] = data["handed_on"] or office_today()
    item = ExecDisbursement(id=uuid.uuid4(), exec_id=exec_id, office_id=auth.office_id,
                            created_by=auth.user_id, updated_by=auth.user_id, **data)
    db.add(item)
    check_handover_covered(db, auth, exec_id)
    audit_create(db, auth, item)
    return disbursement_out(db, save(db, item))


@router.get("/exec-disbursements/{item_id}", response_model=DisbursementOut)
def get_disbursement(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    return disbursement_out(db, load_child(db, auth, ExecDisbursement, item_id, "Handover not found"))


@router.patch("/exec-disbursements/{item_id}", response_model=DisbursementOut)
def update_disbursement(
    item_id: uuid.UUID,
    body: DisbursementUpdate,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    item = load_child(db, auth, ExecDisbursement, item_id, "Handover not found")
    changes = body.model_dump(exclude_unset=True)
    if "client_id" in changes and changes["client_id"] != item.client_id:
        check_beneficiary(db, auth, item.exec_id, changes["client_id"])
    if changes.get("handled_by_id") is not None and changes["handled_by_id"] != item.handled_by_id:
        check_lawyer(db, auth, changes["handled_by_id"], "handled_by_id")
    if "receipt_attachment_id" in changes:
        check_attachment(db, auth, changes["receipt_attachment_id"], item.exec_id, "receipt_attachment_id")
    before = snapshot(item)
    apply_changes(item, changes, auth)
    if "amount" in changes:
        check_handover_covered(db, auth, item.exec_id)
    audit_update(db, auth, item, before)
    return disbursement_out(db, save(db, item))


@router.delete("/exec-disbursements/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_disbursement(
    item_id: uuid.UUID,
    auth: AuthContext = Depends(require_password_changed),
    db: Session = Depends(get_db),
):
    soft_delete(db, auth, load_child(db, auth, ExecDisbursement, item_id, "Handover not found"))
    db.commit()
