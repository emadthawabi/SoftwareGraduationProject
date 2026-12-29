"""links between rows only inside one office

Every foreign key between two office tables gets a second one on (column, office_id), so the
database refuses a link to another office's row. See app/db/same_office.py.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-29 15:00:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The tables other rows point at: they need a unique (id, office_id).
PARENTS = (
    "cases", "clients", "execs", "fee_inst", "inv_lines", "invoices", "judgments", "lists",
    "matters", "ofiles", "receipts", "s_attach", "sessions", "stages", "users",
)
# table: (column, table it points at)
LINKS = {
    "audit": (
        ("user_id", "users"),
    ),
    "auth_sessions": (
        ("user_id", "users"),
    ),
    "case_opps": (
        ("created_by", "users"), ("case_id", "cases"), ("updated_by", "users"),
    ),
    "cases": (
        ("updated_by", "users"), ("created_by", "users"), ("id", "matters"),
    ),
    "clients": (
        ("created_by", "users"), ("updated_by", "users"),
    ),
    "comp_details": (
        ("updated_by", "users"), ("created_by", "users"), ("id", "ofiles"),
    ),
    "deadlines": (
        ("verified_by_id", "users"), ("matter_id", "matters"), ("created_by", "users"), ("updated_by", "users"),
        ("judgment_id", "judgments"),
    ),
    "exec_debtors": (
        ("exec_id", "execs"), ("updated_by", "users"), ("created_by", "users"),
    ),
    "exec_disbursements": (
        ("handled_by_id", "users"), ("created_by", "users"), ("receipt_attachment_id", "s_attach"),
        ("exec_id", "execs"), ("client_id", "clients"), ("updated_by", "users"),
    ),
    "exec_pay": (
        ("receipt_attachment_id", "s_attach"), ("created_by", "users"), ("updated_by", "users"),
        ("exec_id", "execs"),
    ),
    "execs": (
        ("created_by", "users"), ("updated_by", "users"), ("id", "matters"), ("original_case_id", "cases"),
    ),
    "fee_inst": (
        ("matter_id", "matters"), ("created_by", "users"), ("updated_by", "users"),
        ("invoice_line_id", "inv_lines"),
    ),
    "inv_lines": (
        ("updated_by", "users"), ("created_by", "users"), ("invoice_id", "invoices"),
    ),
    "invoices": (
        ("matter_id", "matters"), ("client_id", "clients"), ("updated_by", "users"), ("created_by", "users"),
    ),
    "judgments": (
        ("copy_attachment_id", "s_attach"), ("updated_by", "users"), ("created_by", "users"),
        ("stage_id", "stages"),
    ),
    "land_details": (
        ("id", "ofiles"), ("updated_by", "users"), ("created_by", "users"),
    ),
    "lists": (
        ("updated_by", "users"), ("created_by", "users"),
    ),
    "matters": (
        ("updated_by", "users"), ("created_by", "users"),
    ),
    "ofiles": (
        ("id", "matters"), ("updated_by", "users"), ("created_by", "users"),
    ),
    "payment_allocations": (
        ("receipt_id", "receipts"), ("fee_installment_id", "fee_inst"), ("updated_by", "users"),
        ("invoice_line_id", "inv_lines"), ("created_by", "users"),
    ),
    "receipts": (
        ("received_by_id", "users"), ("created_by", "users"), ("updated_by", "users"),
        ("receipt_attachment_id", "s_attach"), ("client_id", "clients"),
    ),
    "s_attach": (
        ("category_id", "lists"), ("matter_id", "matters"), ("client_id", "clients"), ("updated_by", "users"),
        ("created_by", "users"),
    ),
    "s_clients": (
        ("client_id", "clients"), ("matter_id", "matters"), ("updated_by", "users"), ("created_by", "users"),
    ),
    "s_exp": (
        ("created_by", "users"), ("voucher_attachment_id", "s_attach"), ("matter_id", "matters"),
        ("category_id", "lists"), ("updated_by", "users"),
    ),
    "s_lawyers": (
        ("user_id", "users"), ("matter_id", "matters"), ("created_by", "users"), ("updated_by", "users"),
    ),
    "s_proc": (
        ("stage_id", "stages"), ("created_by", "users"), ("updated_by", "users"), ("matter_id", "matters"),
    ),
    "s_req": (
        ("attachment_id", "s_attach"), ("updated_by", "users"), ("created_by", "users"), ("matter_id", "matters"),
    ),
    "s_tasks": (
        ("attachment_id", "s_attach"), ("updated_by", "users"), ("created_by", "users"), ("assignee_id", "users"),
        ("matter_id", "matters"),
    ),
    "sessions": (
        ("created_by", "users"), ("updated_by", "users"), ("stage_id", "stages"),
        ("minutes_attachment_id", "s_attach"), ("substituting_for_id", "users"), ("attending_lawyer_id", "users"),
        ("previous_session_id", "sessions"),
    ),
    "stages": (
        ("created_by", "users"), ("previous_stage_id", "stages"), ("case_id", "cases"), ("updated_by", "users"),
    ),
    "users": (
        ("created_by", "users"), ("updated_by", "users"),
    ),
}


def unique_name(table: str) -> str:
    return op.f(f"uq_{table}_id_office_id")


def link_name(table: str, column: str, parent: str) -> str:
    return op.f(f"fk_{table}_{column}_office_id_{parent}")


def keep_audit_append_only() -> None:
    """On SQLite the audit table was made again above, which drops the triggers of 0002."""
    if op.get_bind().dialect.name != "sqlite":
        return
    for event in ("update", "delete"):
        op.execute(f"CREATE TRIGGER IF NOT EXISTS audit_no_{event} BEFORE {event.upper()} ON audit "
                   "BEGIN SELECT RAISE(ABORT, 'audit is append-only'); END")


def upgrade() -> None:
    for table in PARENTS:
        with op.batch_alter_table(table) as batch:  # batch: SQLite cannot add a constraint
            batch.create_unique_constraint(unique_name(table), ["id", "office_id"])
    for table, links in LINKS.items():
        with op.batch_alter_table(table) as batch:
            for column, parent in links:
                batch.create_foreign_key(link_name(table, column, parent), parent,
                                         [column, "office_id"], ["id", "office_id"])
    keep_audit_append_only()


def downgrade() -> None:
    for table, links in LINKS.items():
        with op.batch_alter_table(table) as batch:
            for column, parent in links:
                batch.drop_constraint(link_name(table, column, parent), type_="foreignkey")
    for table in PARENTS:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(unique_name(table), type_="unique")
    keep_audit_append_only()
