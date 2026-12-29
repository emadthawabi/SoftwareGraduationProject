"""no counted payments on cancelled or deleted invoices, lines and instalments

A second line of defence behind the code's row locks, in the style of 0004: constraint
triggers checked at COMMIT, with "rule:" messages that the API turns into 409.

Both sides are checked: removing a target that has payments, and adding a payment to a
removed target. The payment side locks the target first, so two transactions are checked
one after the other. Triggers look only at new writes (and only when status or deleted_at
changes), so data that is already wrong does not block the upgrade or its repair.

PostgreSQL only.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-29 12:00:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Allocations that count: not released, on a receipt that is neither deleted nor voided.
COUNTED = """
    SELECT 1 FROM payment_allocations a
    JOIN receipts r ON r.id = a.receipt_id
    WHERE a.deleted_at IS NULL AND r.deleted_at IS NULL AND r.entry_status = 'posted'
""".strip()

FUNCTIONS = {
    # All lines of the invoice count, deleted or not: a deleted invoice may leave its lines live.
    "rule_removed_invoice": f"""
        BEGIN
            IF (NEW.deleted_at IS NOT NULL OR NEW.status = 'cancelled') AND EXISTS (
                {COUNTED} AND a.invoice_line_id IN (SELECT id FROM inv_lines WHERE invoice_id = NEW.id)
            ) THEN
                RAISE EXCEPTION 'rule: a cancelled or deleted invoice cannot have payments';
            END IF;
            RETURN NULL;
        END
    """,
    "rule_removed_line": f"""
        BEGIN
            IF NEW.deleted_at IS NOT NULL AND EXISTS ({COUNTED} AND a.invoice_line_id = NEW.id) THEN
                RAISE EXCEPTION 'rule: a deleted invoice line cannot have payments';
            END IF;
            RETURN NULL;
        END
    """,
    "rule_removed_installment": f"""
        BEGIN
            IF NEW.deleted_at IS NOT NULL AND EXISTS ({COUNTED} AND a.fee_installment_id = NEW.id) THEN
                RAISE EXCEPTION 'rule: a deleted fee instalment cannot have payments';
            END IF;
            RETURN NULL;
        END
    """,
    "rule_payment_on_removed": """
        DECLARE
            invoice uuid;
        BEGIN
            IF NEW.deleted_at IS NOT NULL THEN
                RETURN NULL;
            END IF;
            IF NEW.invoice_line_id IS NOT NULL THEN
                SELECT invoice_id INTO invoice FROM inv_lines WHERE id = NEW.invoice_line_id;
                PERFORM 1 FROM invoices WHERE id = invoice FOR NO KEY UPDATE;
                PERFORM 1 FROM inv_lines WHERE id = NEW.invoice_line_id FOR NO KEY UPDATE;
                IF EXISTS (SELECT 1 FROM invoices WHERE id = invoice
                           AND (deleted_at IS NOT NULL OR status = 'cancelled')) THEN
                    RAISE EXCEPTION 'rule: a cancelled or deleted invoice cannot have payments';
                END IF;
                IF EXISTS (SELECT 1 FROM inv_lines WHERE id = NEW.invoice_line_id AND deleted_at IS NOT NULL) THEN
                    RAISE EXCEPTION 'rule: a deleted invoice line cannot have payments';
                END IF;
            ELSE
                PERFORM 1 FROM fee_inst WHERE id = NEW.fee_installment_id FOR NO KEY UPDATE;
                IF EXISTS (SELECT 1 FROM fee_inst WHERE id = NEW.fee_installment_id AND deleted_at IS NOT NULL) THEN
                    RAISE EXCEPTION 'rule: a deleted fee instalment cannot have payments';
                END IF;
            END IF;
            RETURN NULL;
        END
    """,
}

# (trigger name, table, events, function)
TRIGGERS = (
    ("rule_invoice_removed", "invoices", "INSERT OR UPDATE OF status, deleted_at", "rule_removed_invoice"),
    ("rule_inv_line_removed", "inv_lines", "UPDATE OF deleted_at", "rule_removed_line"),
    ("rule_fee_inst_removed", "fee_inst", "UPDATE OF deleted_at", "rule_removed_installment"),
    ("rule_payment_on_removed", "payment_allocations", "INSERT OR UPDATE", "rule_payment_on_removed"),
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for name, body in FUNCTIONS.items():
        op.execute(f"CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$ {body} $$")
    for name, table, events, function in TRIGGERS:
        op.execute(f"""
            CREATE CONSTRAINT TRIGGER {name} AFTER {events} ON {table}
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION {function}()
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for name, table, _, _ in TRIGGERS:
        op.execute(f"DROP TRIGGER IF EXISTS {name} ON {table}")
    for name in FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {name}()")
