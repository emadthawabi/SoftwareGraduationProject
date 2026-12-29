"""Database safety rules of migration 0004 (PostgreSQL only).

Each test writes straight to a migrated database, skipping the API's own checks,
and expects PostgreSQL to refuse at commit. On SQLite these tests are skipped.
"""
import asyncio
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.db.session import owner_engine as engine
from app.main import database_rule_handler
from app.models.case import Case
from app.models.client import Client, ClientType
from app.models.execution import Exec, ExecDisbursement, ExecPayment
from app.models.finance import (
    FeeInstallment,
    Invoice,
    InvoiceLine,
    InvoiceLineKind,
    InvoiceStatus,
    PaymentAllocation,
    PaymentMethod,
    Receipt,
    ReceiptEntryStatus,
)
from app.models.matter import Matter, MatterType
from app.models.office import Office
from app.models.office_file import CompanyDetails, OfficeFile, OfficeFileKind
from tests.conftest import reset_tables

BACKEND = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 20)

@pytest.fixture
def db():
    if engine.dialect.name != "postgresql":
        pytest.skip("database rules exist on PostgreSQL only")
    reset_tables()
    cfg = Config(str(BACKEND / "alembic.ini"))
    command.upgrade(cfg, "head")
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")
        reset_tables()


def save(db, *rows):
    """Insert in the given order (details after their file), then commit."""
    for row in rows:
        db.add(row)
        db.flush()
    db.commit()
    return rows[0] if len(rows) == 1 else rows


def refused(db, message):
    """The commit must fail with a database rule containing this message."""
    with pytest.raises(DBAPIError) as error:
        db.commit()
    db.rollback()
    assert "rule:" in str(error.value.orig) and message in str(error.value.orig), str(error.value.orig)


@pytest.fixture
def books(db):
    """An office with a client, a case, an issued invoice (1000 fees + 500 court fees) and an instalment."""
    office = save(db, Office(name="مكتب"))
    client = save(db, Client(office_id=office.id, type=ClientType.individual, name="أحمد"))
    matter = Matter(id=uuid.uuid4(), office_id=office.id, type=MatterType.case, title="قضية", internal_no="1")
    save(db, matter, Case(id=matter.id, office_id=office.id))
    invoice = save(db, Invoice(office_id=office.id, matter_id=matter.id, client_id=client.id, number="2026/0001",
                               status=InvoiceStatus.issued, issued_on=TODAY))
    fees, court = save(db, InvoiceLine(office_id=office.id, invoice_id=invoice.id, description="أتعاب",
                                       kind=InvoiceLineKind.fees, amount=Decimal("1000")),
                       InvoiceLine(office_id=office.id, invoice_id=invoice.id, description="رسوم",
                                   kind=InvoiceLineKind.court_fees, amount=Decimal("500")))
    installment = save(db, FeeInstallment(office_id=office.id, matter_id=matter.id, amount=Decimal("800")))
    return {"office": office, "client": client, "matter": matter, "invoice": invoice, "fees": fees,
            "court": court, "installment": installment}


def receipt(db, books, amount, **extra):
    return save(db, Receipt(office_id=books["office"].id, client_id=books["client"].id, amount=Decimal(amount),
                            received_on=TODAY, method=PaymentMethod.cash, **extra))


def allocation(books, receipt_row, amount, line=None, installment=None):
    return PaymentAllocation(office_id=books["office"].id, receipt_id=receipt_row.id, amount=Decimal(amount),
                             invoice_line_id=line.id if line else None,
                             fee_installment_id=installment.id if installment else None)


def test_amounts_must_be_positive(db, books):
    db.add(Receipt(office_id=books["office"].id, client_id=books["client"].id, amount=Decimal("0"),
                   received_on=TODAY, method=PaymentMethod.cash))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_valid_money_commits(db, books):
    paid = receipt(db, books, "2000")
    save(db, allocation(books, paid, "1000", line=books["fees"]),
         allocation(books, paid, "500", line=books["court"]),
         allocation(books, paid, "500", installment=books["installment"]))
    voided = receipt(db, books, "100")
    row = save(db, allocation(books, voided, "100", installment=books["installment"]))
    row.deleted_at = voided.created_at
    voided.entry_status = ReceiptEntryStatus.voided
    db.commit()


def test_allocations_never_exceed_the_receipt(db, books):
    paid = receipt(db, books, "100")
    db.add_all([allocation(books, paid, "60", line=books["fees"]), allocation(books, paid, "50", line=books["court"])])
    refused(db, "allocations exceed the receipt amount")
    save(db, allocation(books, paid, "100", line=books["fees"]))
    paid.amount = Decimal("90")
    refused(db, "allocations exceed the receipt amount")


def test_voided_receipt_keeps_no_allocations(db, books):
    paid = receipt(db, books, "100")
    save(db, allocation(books, paid, "100", line=books["fees"]))
    paid.entry_status = ReceiptEntryStatus.voided
    refused(db, "voided receipt")
    voided = receipt(db, books, "50", entry_status=ReceiptEntryStatus.voided)
    db.add(allocation(books, voided, "50", line=books["fees"]))
    refused(db, "voided receipt")


def test_targets_are_never_overpaid(db, books):
    first, second = receipt(db, books, "600"), receipt(db, books, "600")
    save(db, allocation(books, first, "600", line=books["fees"]))
    db.add(allocation(books, second, "500", line=books["fees"]))
    refused(db, "invoice line amount")
    save(db, allocation(books, second, "600", installment=books["installment"]))
    third = receipt(db, books, "300")
    db.add(allocation(books, third, "300", installment=books["installment"]))
    refused(db, "fee instalment amount")
    books["installment"].amount = Decimal("500")
    refused(db, "payments exceed the amount")
    books["fees"].amount = Decimal("100")
    refused(db, "payments exceed the amount")


def test_tied_instalment_is_never_counted_twice(db, books):
    paid = receipt(db, books, "800")
    save(db, allocation(books, paid, "100", installment=books["installment"]))
    books["installment"].invoice_line_id = books["fees"].id
    refused(db, "cannot be tied")
    tied = save(db, FeeInstallment(office_id=books["office"].id, matter_id=books["matter"].id,
                                   amount=Decimal("500"), invoice_line_id=books["court"].id))
    db.add(allocation(books, paid, "100", installment=tied))
    refused(db, "paid through its invoice line only")


def test_two_transactions_cannot_over_allocate_together(db, books):
    paid = receipt(db, books, "100")
    db.add(allocation(books, paid, "60", line=books["fees"]))
    db.flush()
    with Session(engine) as other:
        other.add(allocation(books, paid, "50", line=books["court"]))
        other.commit()
    refused(db, "allocations exceed the receipt amount")


def test_handed_over_never_exceeds_collected(db, books):
    office_id = books["office"].id
    matter = Matter(id=uuid.uuid4(), office_id=office_id, type=MatterType.enforcement, title="تنفيذ", internal_no="2")
    save(db, matter, Exec(id=matter.id, office_id=office_id, exec_no="ت/1"))
    payment = save(db, ExecPayment(office_id=office_id, exec_id=matter.id, amount=Decimal("1000"), paid_on=TODAY))
    handover = lambda amount: ExecDisbursement(office_id=office_id, exec_id=matter.id, client_id=books["client"].id,
                                               amount=Decimal(amount), handed_on=TODAY)
    db.add(handover("1000.01"))
    refused(db, "handed over exceeds collected")
    save(db, handover("700"))
    payment.amount = Decimal("600")
    refused(db, "handed over exceeds collected")
    db.add(handover("200"))
    db.flush()
    with Session(engine) as other:
        other.add(handover("200"))
        other.commit()
    refused(db, "handed over exceeds collected")


def test_files_always_have_their_details(db, books):
    office_id = books["office"].id
    db.add(Matter(office_id=office_id, type=MatterType.case, title="بلا تفاصيل", internal_no="3"))
    refused(db, "must have its case details")
    matter = Matter(id=uuid.uuid4(), office_id=office_id, type=MatterType.office, title="شركة", internal_no="4")
    db.add(matter)
    db.flush()
    db.add(OfficeFile(id=matter.id, office_id=office_id, kind=OfficeFileKind.company))
    refused(db, "company office file must have its details")
    matter = Matter(id=uuid.uuid4(), office_id=office_id, type=MatterType.office, title="شركة", internal_no="5")
    save(db, matter, OfficeFile(id=matter.id, office_id=office_id, kind=OfficeFileKind.company),
         CompanyDetails(id=matter.id, office_id=office_id, company_name="شركة"))


def test_rule_errors_become_409():
    error = DBAPIError("COMMIT", {}, Exception("rule: allocations exceed the receipt amount\nCONTEXT: PL/pgSQL"))
    response = asyncio.run(database_rule_handler(None, error))
    assert response.status_code == 409
    assert response.body == '{"detail":"allocations exceed the receipt amount"}'.encode()
    with pytest.raises(DBAPIError):
        asyncio.run(database_rule_handler(None, DBAPIError("SELECT", {}, Exception("connection lost"))))


# ----- migration 0005: removed invoices, lines and instalments have no counted payments -----

def pay(db, books, amount="100", **target):
    paid = receipt(db, books, amount)
    return paid, save(db, allocation(books, paid, amount, **target))


@pytest.mark.parametrize("change", ["cancel", "delete"])
def test_paid_invoice_cannot_be_cancelled_or_deleted(db, books, change):
    paid, row = pay(db, books, line=books["fees"])
    invoice = books["invoice"]
    if change == "cancel":
        invoice.status = InvoiceStatus.cancelled
    else:
        invoice.deleted_at = paid.created_at  # its lines stay live
    refused(db, "cancelled or deleted invoice cannot have payments")


def test_paid_line_and_instalment_cannot_be_deleted(db, books):
    paid, _ = pay(db, books, line=books["fees"])
    books["fees"].deleted_at = paid.created_at
    refused(db, "deleted invoice line cannot have payments")
    pay(db, books, installment=books["installment"])
    books["installment"].deleted_at = paid.created_at
    refused(db, "deleted fee instalment cannot have payments")


def test_released_or_voided_payments_do_not_block(db, books):
    paid, row = pay(db, books, line=books["fees"])
    paid.entry_status = ReceiptEntryStatus.voided
    row.deleted_at = paid.created_at
    db.commit()
    books["invoice"].status = InvoiceStatus.cancelled
    books["fees"].deleted_at = paid.created_at
    db.commit()


def test_removed_targets_get_no_payments(db, books):
    books["invoice"].status = InvoiceStatus.cancelled
    books["installment"].deleted_at = books["client"].created_at
    db.commit()
    paid = receipt(db, books, "100")
    db.add(allocation(books, paid, "100", line=books["fees"]))
    refused(db, "cancelled or deleted invoice cannot have payments")
    db.add(allocation(books, paid, "100", installment=books["installment"]))
    refused(db, "deleted fee instalment cannot have payments")


def test_cancel_and_payment_in_two_transactions(db, books):
    paid = receipt(db, books, "100")
    db.add(allocation(books, paid, "100", line=books["fees"]))
    db.flush()
    with Session(engine) as other:
        other.execute(text("SET LOCAL lock_timeout = '5s'"))
        other.get(Invoice, books["invoice"].id).status = InvoiceStatus.cancelled
        other.commit()
    refused(db, "cancelled or deleted invoice cannot have payments")


def test_wrong_data_does_not_block_the_upgrade(db, books):
    cfg = Config(str(BACKEND / "alembic.ini"))
    # Read every row now and never again: 0004 lacks columns that the models have today.
    db.expire_on_commit = False
    for row in list(db):
        db.refresh(row)
    db.commit()
    command.downgrade(cfg, "0004")
    paid, _ = pay(db, books, line=books["fees"])
    books["invoice"].status = InvoiceStatus.cancelled
    db.commit()
    command.upgrade(cfg, "head")
    books["invoice"].notes = "ملاحظة"  # unrelated changes of the wrong row still work
    db.commit()
