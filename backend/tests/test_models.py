import uuid
from datetime import date

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.models as m
from app.db.base import Base


@pytest.fixture
def db():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def foreign_keys_on(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def office_case(db):
    office = m.Office(name="مكتب الاختبار")
    db.add(office)
    db.flush()
    user = m.User(office_id=office.id, name="نائل", email="nael@example.com",
                  password_hash="x", role=m.UserRole.lawyer)
    matter = m.Matter(office_id=office.id, type=m.MatterType.case, title="نزاع ميراث", internal_no="م-1")
    db.add_all([user, matter])
    db.flush()
    db.add(m.Case(id=matter.id, office_id=office.id))
    db.commit()
    return office, matter


def client(db, office, name="أحمد"):
    c = m.Client(office_id=office.id, type=m.ClientType.individual, name=name)
    db.add(c)
    db.flush()
    return c


def test_valid_rows_are_accepted(db, office_case):
    office, matter = office_case
    assert db.get(m.Case, matter.id) is not None
    assert db.get(m.Matter, matter.id).currency == "ILS"
    assert db.get(m.Matter, matter.id).status == m.MatterStatus.open


def test_detail_type_must_match_matter_type(db, office_case):
    office, matter = office_case
    db.add(m.Exec(id=matter.id, office_id=office.id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_internal_no_is_unique_per_office(db, office_case):
    office, _ = office_case
    db.add(m.Matter(office_id=office.id, type=m.MatterType.case, title="أخرى", internal_no="م-1"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_same_internal_no_allowed_in_another_office(db, office_case):
    other = m.Office(name="مكتب آخر")
    db.add(other)
    db.flush()
    db.add(m.Matter(office_id=other.id, type=m.MatterType.case, title="أخرى", internal_no="م-1"))
    db.flush()


@pytest.mark.parametrize("targets", ["none", "both"])
def test_allocation_needs_exactly_one_target(db, office_case, targets):
    office, matter = office_case
    c = client(db, office)
    receipt = m.Receipt(office_id=office.id, client_id=c.id, amount=100,
                        received_on=date.today(), method=m.PaymentMethod.cash)
    invoice = m.Invoice(office_id=office.id, matter_id=matter.id, client_id=c.id, number="1")
    db.add_all([receipt, invoice])
    db.flush()
    line = m.InvoiceLine(office_id=office.id, invoice_id=invoice.id, description="أتعاب",
                         kind=m.InvoiceLineKind.fees, amount=100)
    inst = m.FeeInstallment(office_id=office.id, matter_id=matter.id, amount=100)
    db.add_all([line, inst])
    db.flush()
    alloc = m.PaymentAllocation(office_id=office.id, receipt_id=receipt.id, amount=50)
    if targets == "both":
        alloc.invoice_line_id, alloc.fee_installment_id = line.id, inst.id
    db.add(alloc)
    with pytest.raises(IntegrityError):
        db.flush()


def test_attachment_has_at_most_one_owner(db, office_case):
    office, matter = office_case
    c = client(db, office)
    db.add(m.Attachment(office_id=office.id, matter_id=matter.id, client_id=c.id, name="f.pdf",
                        mime_type="application/pdf", size_bytes=1, storage_key="k", sha256="0" * 64))
    with pytest.raises(IntegrityError):
        db.flush()


def test_only_one_principal_client_per_matter(db, office_case):
    office, matter = office_case
    a, b = client(db, office, "أ"), client(db, office, "ب")
    db.add_all([
        m.MatterClient(office_id=office.id, matter_id=matter.id, client_id=a.id, is_principal=True),
        m.MatterClient(office_id=office.id, matter_id=matter.id, client_id=b.id, is_principal=True),
    ])
    with pytest.raises(IntegrityError):
        db.flush()


def test_user_email_is_unique(db, office_case):
    office, _ = office_case
    db.add(m.User(office_id=office.id, name="آخر", email="nael@example.com",
                  password_hash="x", role=m.UserRole.lawyer))
    with pytest.raises(IntegrityError):
        db.flush()


def test_ids_are_uuids(db, office_case):
    _, matter = office_case
    assert isinstance(matter.id, uuid.UUID)
