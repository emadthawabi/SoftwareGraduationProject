"""The row locks with two real database sessions (PostgreSQL only; skipped on SQLite).

The first session holds the lock and an uncommitted payment, then an API request arrives. It must
wait, and after the first commits it must see the payment. The tables are built from the models,
without the rules of migrations 0004 and 0005, so only the locks in the code are tested.
Lock and statement timeouts make a mistake fail instead of hanging.
"""
import threading
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import event, select

from app.api import receipts as receipts_api
from app.api.common import office_today
from app.db.session import SessionLocal, engine, owner_engine
from app.models.finance import InvoiceStatus, PaymentAllocation, PaymentMethod, Receipt
from app.services import money_locks
from tests.test_fee_installments import add as add_installment
from tests.test_invoices import create as create_invoice, file_with_client
from tests.test_receipts import issued_invoice, receive


def set_timeouts(dbapi_connection, _):
    cursor = dbapi_connection.cursor()
    cursor.execute("SET lock_timeout = '10s'")
    cursor.execute("SET statement_timeout = '15s'")
    cursor.close()
    dbapi_connection.commit()


@pytest.fixture
def timeouts():
    if engine.dialect.name != "postgresql":
        pytest.skip("row locks exist on PostgreSQL only")
    event.listen(engine, "connect", set_timeouts)
    engine.dispose()
    yield
    event.remove(engine, "connect", set_timeouts)
    engine.dispose()


@pytest.fixture
def world(timeouts, seed, admin_client):
    case, person = file_with_client(admin_client)
    auth = SimpleNamespace(office_id=seed["office"].id, user_id=seed["admin"].id)
    return SimpleNamespace(client=admin_client, case=case, person=person, auth=auth)


def add_payment(db, world, **target):
    receipt = Receipt(id=uuid.uuid4(), office_id=world.auth.office_id, client_id=uuid.UUID(world.person["id"]),
                      amount=Decimal("100"), received_on=office_today(), method=PaymentMethod.cash)
    db.add(receipt)
    db.flush()
    db.add(PaymentAllocation(office_id=world.auth.office_id, receipt_id=receipt.id, amount=Decimal("100"),
                             **target))
    db.flush()


def waiting_for_a_lock() -> bool:
    with owner_engine.connect() as connection:  # the app's role cannot see what others wait for
        return connection.exec_driver_sql(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND wait_event_type = 'Lock'").scalar() > 0


def while_held(world, hold, request):
    """Runs `hold` in an open transaction, sends `request`, commits once it waits. Returns the answer."""
    answers = []
    thread = threading.Thread(target=lambda: answers.append(request()), daemon=True)
    with SessionLocal(info={"office_id": world.auth.office_id}) as db:
        hold(db)
        thread.start()
        deadline = time.monotonic() + 8
        while not waiting_for_a_lock():
            assert thread.is_alive(), f"the request did not wait: {[a.text for a in answers]}"
            assert time.monotonic() < deadline, "the request never waited for a lock"
            time.sleep(0.05)
        db.commit()
    thread.join(20)
    assert answers, "the request failed or is still waiting"
    return answers[0]


def test_cancel_waits_for_a_payment(world):
    invoice = issued_invoice(world.client, world.case["id"])

    def hold(db):
        money_locks.lock_invoice(db, world.auth, uuid.UUID(invoice["id"]))
        add_payment(db, world, invoice_line_id=uuid.UUID(invoice["lines"][0]["id"]))

    answer = while_held(world, hold, lambda: world.client.post(f"/api/invoices/{invoice['id']}/cancel"))
    assert answer.status_code == 409, answer.text


def test_delete_draft_waits_for_issue_and_payment(world):
    invoice = create_invoice(world.client, world.case["id"])

    def hold(db):
        money_locks.lock_invoice(db, world.auth, uuid.UUID(invoice["id"])).status = InvoiceStatus.issued
        add_payment(db, world, invoice_line_id=uuid.UUID(invoice["lines"][0]["id"]))

    answer = while_held(world, hold, lambda: world.client.delete(f"/api/invoices/{invoice['id']}"))
    assert answer.status_code == 409, answer.text


def test_line_change_waits_for_issue(world):
    invoice = create_invoice(world.client, world.case["id"])

    def hold(db):
        money_locks.lock_invoice(db, world.auth, uuid.UUID(invoice["id"])).status = InvoiceStatus.issued
        db.flush()

    url = f"/api/invoice-lines/{invoice['lines'][0]['id']}"
    answer = while_held(world, hold, lambda: world.client.patch(url, json={"amount": "999"}))
    assert answer.status_code == 409, answer.text


@pytest.mark.parametrize("url,detail", [
    ("/api/fee-installments/{item}", "This instalment has payments; release them first"),
    ("/api/cases/{case}", money_locks.FILE_HAS_MONEY),
])
def test_delete_waits_for_an_instalment_payment(world, url, detail):
    item = add_installment(world.client, world.case["id"], amount="100")

    def hold(db):
        money_locks.lock_installment(db, world.auth, uuid.UUID(item["id"]))
        add_payment(db, world, fee_installment_id=uuid.UUID(item["id"]))

    url = url.format(item=item["id"], case=world.case["id"])
    answer = while_held(world, hold, lambda: world.client.delete(url))
    assert (answer.status_code, answer.json()) == (409, {"detail": detail})


def test_release_waits_for_the_other_release(world):
    invoice = issued_invoice(world.client, world.case["id"])
    receipt = receive(world.client, world.person["id"], amount="100",
                      allocations=[{"invoice_id": invoice["id"]}])
    allocation_id = receipt["allocations"][0]["id"]

    def hold(db):
        receipts_api.lock_receipt(db, world.auth, uuid.UUID(receipt["id"]))
        row = db.scalar(select(PaymentAllocation).where(PaymentAllocation.id == uuid.UUID(allocation_id)))
        row.deleted_at = datetime.now(timezone.utc)
        db.flush()

    answer = while_held(world, hold, lambda: world.client.delete(f"/api/allocations/{allocation_id}"))
    assert answer.status_code == 404, answer.text
