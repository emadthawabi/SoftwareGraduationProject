"""row-level security: the app's database user sees one office at a time

The app works as a limited role named after the database: legal_office -> legal_office_app. For it, every table shows and accepts only the
rows of the office named in the setting app.office_id, which the app sets at the start of each
transaction (app/db/session.py). Without the setting it sees nothing. So a forgotten filter in the
code returns nothing, instead of another office's files.

The role also has only the rights the app needs: it never deletes, it cannot change the audit log,
and it cannot create, suspend or reactivate an office. Migrations and the command line keep using
the owner's connection, which is not limited.

A new table needs its own GRANT and policy in its migration: tests/test_row_security.py checks that.

PostgreSQL only.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-29 15:30:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OFFICE = "nullif(current_setting('app.office_id', true), '')::uuid"
TABLES = (  # with office_id
    "users", "audit", "auth_sessions", "clients", "lists", "matters", "cases", "invoices",
    "ofiles", "s_attach", "s_clients", "s_lawyers", "case_opps", "comp_details", "execs", "inv_lines",
    "land_details", "receipts", "s_exp", "s_req", "s_tasks", "stages", "exec_debtors", "exec_disbursements",
    "exec_pay", "fee_inst", "judgments", "s_proc", "sessions", "deadlines", "payment_allocations",
)

# Login and refresh start without an office. These two answer only "which office?", for one exact
# email or token; everything after that is read under the policies like any other request.
LOOKUPS = {
    "office_of_email": "SELECT office_id FROM public.users WHERE email = $1",
    "office_of_token": "SELECT office_id FROM public.auth_sessions WHERE refresh_token_hash = $1",
}


def app_role(database: str) -> str:
    """Quoted. One role per database: roles belong to the whole server, and the tests must not touch the real one."""
    return '"' + f"{database}_app".replace('"', '""') + '"'


def statements(database: str) -> list[str]:
    """Everything the upgrade runs. The tests use it too, on tables made from the models."""
    role = app_role(database)
    name_text = f"{database}_app".replace("'", "''")
    sql = [
        # It may be there already, from an earlier upgrade.
        f"""DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{name_text}') THEN
                CREATE ROLE {role} NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
            END IF;
        END $$""",
        f"GRANT USAGE ON SCHEMA public TO {role}",
        f"GRANT SELECT ON offices TO {role}",
        f"GRANT UPDATE (name, phone, address, updated_at) ON offices TO {role}",
        "ALTER TABLE offices ENABLE ROW LEVEL SECURITY",
        f"CREATE POLICY own_office ON offices USING (id = (SELECT {OFFICE}))",
    ]
    for table in TABLES:
        rights = "SELECT, INSERT" if table == "audit" else "SELECT, INSERT, UPDATE"
        sql += [
            f"GRANT {rights} ON {table} TO {role}",
            f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
            f"CREATE POLICY own_office ON {table} USING (office_id = (SELECT {OFFICE}))",
        ]
    for name, query in LOOKUPS.items():
        sql += [
            f"""CREATE OR REPLACE FUNCTION {name}(text) RETURNS uuid
                LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$ {query} $$""",
            f"REVOKE ALL ON FUNCTION {name}(text) FROM PUBLIC",
            f"GRANT EXECUTE ON FUNCTION {name}(text) TO {role}",
        ]
    return sql


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for statement in statements(op.get_bind().engine.url.database):
            op.execute(statement)


def downgrade() -> None:
    """The role stays, without rights: the running app may still be logged in as it."""
    if op.get_bind().dialect.name != "postgresql":
        return
    role = app_role(op.get_bind().engine.url.database)
    for name in LOOKUPS:
        op.execute(f"DROP FUNCTION IF EXISTS {name}(text)")
    for table in ("offices", *TABLES):
        op.execute(f"DROP POLICY IF EXISTS own_office ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON {table} FROM {role}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {role}")
