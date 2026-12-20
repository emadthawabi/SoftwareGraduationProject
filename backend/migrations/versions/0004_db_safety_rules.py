"""database safety rules

The code already checks every rule below. These make PostgreSQL refuse bad data
too, so a future bug, a script, or two requests at the same moment cannot break them.

- Amounts of money rows must be greater than 0 (CHECK constraints).
- Rules that need other rows are constraint triggers, checked at COMMIT
  (DEFERRABLE INITIALLY DEFERRED). The code's own checks therefore run first and
  give their normal answers; the triggers only catch what slipped past. Each one
  first locks the parent row (FOR NO KEY UPDATE, which does not clash with the
  light locks foreign keys take), so two transactions are checked one after the other.
- Every error message starts with "rule:"; the API turns those into 409.

PostgreSQL only: SQLite is used for quick local tests, whose tables are built from
the models (which carry the same CHECK constraints).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-20 12:00:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

POSITIVE_AMOUNT_TABLES = (
    "s_exp", "exec_pay", "exec_disbursements", "inv_lines", "fee_inst", "receipts", "payment_allocations",
)

# Allocations that count: not released, on a receipt that is neither deleted nor voided.
COUNTED = """
    SELECT coalesce(sum(a.amount), 0) FROM payment_allocations a
    JOIN receipts r ON r.id = a.receipt_id
    WHERE a.deleted_at IS NULL AND r.deleted_at IS NULL AND r.entry_status = 'posted'
"""

FUNCTIONS = {
    # A receipt: its allocations never exceed it, and a voided receipt has none.
    "rule_receipt_allocations": """
        DECLARE
            target uuid;
            r receipts%ROWTYPE;
            used numeric;
        BEGIN
            IF TG_TABLE_NAME = 'receipts' THEN
                target := NEW.id;
            ELSE
                target := NEW.receipt_id;
            END IF;
            SELECT * INTO r FROM receipts WHERE id = target FOR NO KEY UPDATE;
            SELECT coalesce(sum(amount), 0) INTO used FROM payment_allocations
            WHERE payment_allocations.receipt_id = r.id AND deleted_at IS NULL;
            IF used > 0 AND r.entry_status <> 'posted' THEN
                RAISE EXCEPTION 'rule: a voided receipt cannot have allocations';
            END IF;
            IF used > r.amount THEN
                RAISE EXCEPTION 'rule: allocations exceed the receipt amount';
            END IF;
            RETURN NULL;
        END
    """,
    # An allocation's target: never paid beyond its amount; a tied instalment is paid
    # through its invoice line only (never counted twice).
    "rule_allocation_target": f"""
        DECLARE
            target_amount numeric;
            tied uuid;
            paid numeric;
        BEGIN
            IF NEW.deleted_at IS NOT NULL THEN
                RETURN NULL;
            END IF;
            IF NEW.invoice_line_id IS NOT NULL THEN
                PERFORM 1 FROM invoices i JOIN inv_lines l ON l.invoice_id = i.id
                WHERE l.id = NEW.invoice_line_id FOR NO KEY UPDATE OF i;
                SELECT amount INTO target_amount FROM inv_lines WHERE id = NEW.invoice_line_id;
                {COUNTED.strip()} AND a.invoice_line_id = NEW.invoice_line_id
                INTO paid;
                IF paid > target_amount THEN
                    RAISE EXCEPTION 'rule: payments exceed the invoice line amount';
                END IF;
            ELSE
                SELECT amount, invoice_line_id INTO target_amount, tied FROM fee_inst
                WHERE id = NEW.fee_installment_id FOR NO KEY UPDATE;
                IF tied IS NOT NULL THEN
                    RAISE EXCEPTION 'rule: a tied fee instalment is paid through its invoice line only';
                END IF;
                {COUNTED.strip()} AND a.fee_installment_id = NEW.fee_installment_id
                INTO paid;
                IF paid > target_amount THEN
                    RAISE EXCEPTION 'rule: payments exceed the fee instalment amount';
                END IF;
            END IF;
            RETURN NULL;
        END
    """,
    # An instalment or a line changed: still not paid beyond its amount, and an
    # instalment with its own payments cannot be tied to a line.
    "rule_paid_target": f"""
        DECLARE
            paid numeric;
        BEGIN
            IF NEW.deleted_at IS NOT NULL THEN
                RETURN NULL;
            END IF;
            IF TG_TABLE_NAME = 'fee_inst' THEN
                PERFORM 1 FROM fee_inst WHERE id = NEW.id FOR NO KEY UPDATE;
                {COUNTED.strip()} AND a.fee_installment_id = NEW.id INTO paid;
                IF paid > 0 AND NEW.invoice_line_id IS NOT NULL THEN
                    RAISE EXCEPTION 'rule: an instalment with its own payments cannot be tied to an invoice line';
                END IF;
            ELSE
                PERFORM 1 FROM invoices WHERE id = NEW.invoice_id FOR NO KEY UPDATE;
                {COUNTED.strip()} AND a.invoice_line_id = NEW.id INTO paid;
            END IF;
            IF paid > NEW.amount THEN
                RAISE EXCEPTION 'rule: payments exceed the amount';
            END IF;
            RETURN NULL;
        END
    """,
    # An enforcement file: handed over to clients never exceeds what was collected.
    "rule_exec_handover": """
        DECLARE
            collected numeric;
            handed numeric;
        BEGIN
            PERFORM 1 FROM execs WHERE id = NEW.exec_id FOR NO KEY UPDATE;
            SELECT coalesce(sum(amount), 0) INTO collected FROM exec_pay
            WHERE exec_id = NEW.exec_id AND deleted_at IS NULL;
            SELECT coalesce(sum(amount), 0) INTO handed FROM exec_disbursements
            WHERE exec_id = NEW.exec_id AND deleted_at IS NULL;
            IF handed > collected THEN
                RAISE EXCEPTION 'rule: handed over exceeds collected on this enforcement file';
            END IF;
            RETURN NULL;
        END
    """,
    # A file always has the detail row of its type.
    "rule_matter_detail": """
        BEGIN
            IF NEW.deleted_at IS NOT NULL THEN
                RETURN NULL;
            END IF;
            IF (NEW.type = 'case' AND NOT EXISTS (SELECT 1 FROM cases WHERE id = NEW.id))
               OR (NEW.type = 'enforcement' AND NOT EXISTS (SELECT 1 FROM execs WHERE id = NEW.id))
               OR (NEW.type = 'office' AND NOT EXISTS (SELECT 1 FROM ofiles WHERE id = NEW.id)) THEN
                RAISE EXCEPTION 'rule: a file must have its % details', NEW.type;
            END IF;
            RETURN NULL;
        END
    """,
    # A company or land office file always has its details row.
    "rule_office_file_detail": """
        BEGIN
            IF NEW.deleted_at IS NOT NULL THEN
                RETURN NULL;
            END IF;
            IF (NEW.kind = 'company' AND NOT EXISTS (SELECT 1 FROM comp_details WHERE id = NEW.id))
               OR (NEW.kind = 'land' AND NOT EXISTS (SELECT 1 FROM land_details WHERE id = NEW.id)) THEN
                RAISE EXCEPTION 'rule: a % office file must have its details', NEW.kind;
            END IF;
            RETURN NULL;
        END
    """,
}

# (trigger name, table, events, function)
TRIGGERS = (
    ("rule_receipt_on_allocation", "payment_allocations", "INSERT OR UPDATE", "rule_receipt_allocations"),
    ("rule_receipt_on_receipt", "receipts", "UPDATE", "rule_receipt_allocations"),
    ("rule_allocation_target", "payment_allocations", "INSERT OR UPDATE", "rule_allocation_target"),
    ("rule_fee_inst_paid", "fee_inst", "INSERT OR UPDATE", "rule_paid_target"),
    ("rule_inv_line_paid", "inv_lines", "UPDATE", "rule_paid_target"),
    ("rule_exec_on_payment", "exec_pay", "UPDATE", "rule_exec_handover"),
    ("rule_exec_on_handover", "exec_disbursements", "INSERT OR UPDATE", "rule_exec_handover"),
    ("rule_matter_detail", "matters", "INSERT OR UPDATE", "rule_matter_detail"),
    ("rule_office_file_detail", "ofiles", "INSERT OR UPDATE", "rule_office_file_detail"),
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in POSITIVE_AMOUNT_TABLES:
        op.create_check_constraint(op.f(f"ck_{table}_amount_positive"), table, "amount > 0")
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
    for table in POSITIVE_AMOUNT_TABLES:
        op.drop_constraint(op.f(f"ck_{table}_amount_positive"), table, type_="check")
