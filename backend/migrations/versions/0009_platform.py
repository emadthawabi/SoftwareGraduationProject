"""the platform: owners, trial requests, and the end date of an office

The owner pages work as a second limited role, <database>_platform. Besides the platform's own tables
it may read and change the state of offices, and add a new office's first admin, lists and audit rows.
It has no rights on any other table, so it cannot read clients, files or money. The numbers it shows
come from platform_office_stats(), which gives totals only.

The web app's role gets one right here: to add a trial request.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-29 18:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("platform_owners", "platform_sessions", "trial_requests", "platform_log")
STATS = """
    SELECT o.id, (SELECT count(*) FROM public.users u WHERE u.office_id = o.id AND u.is_active),
           (SELECT coalesce(sum(a.size_bytes), 0)::bigint FROM public.s_attach a WHERE a.office_id = o.id),
           (SELECT max(u.last_login_at) FROM public.users u WHERE u.office_id = o.id)
    FROM public.offices o
"""


def role(database: str, name: str) -> str:
    return '"' + f"{database}_{name}".replace('"', '""') + '"'


def statements(database: str) -> list[str]:
    """The rights. The tests use this too, on tables made from the models."""
    app, platform = role(database, "app"), role(database, "platform")
    text = f"{database}_platform".replace("'", "''")
    return [
        f"""DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{text}') THEN
                CREATE ROLE {platform} NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
            END IF;
        END $$""",
        f"GRANT USAGE ON SCHEMA public TO {platform}",
        f"GRANT SELECT, INSERT, UPDATE ON platform_sessions, trial_requests TO {platform}",
        f"GRANT SELECT, UPDATE ON platform_owners TO {platform}",
        f"GRANT SELECT, INSERT ON platform_log TO {platform}",
        f"GRANT SELECT, INSERT ON offices TO {platform}",
        f"GRANT UPDATE (status, ends_on, updated_at) ON offices TO {platform}",
        f"CREATE POLICY every_office ON offices TO {platform} USING (true)",
        # Only for the office being made: the policy own_office (0008) holds for this role too.
        f"GRANT INSERT, SELECT (id, office_id, created_at, updated_at) ON users TO {platform}",
        f"GRANT INSERT, SELECT ON lists TO {platform}",
        f"GRANT INSERT ON audit TO {platform}",
        f"GRANT EXECUTE ON FUNCTION office_of_email(text) TO {platform}",
        f"""CREATE OR REPLACE FUNCTION platform_office_stats()
            RETURNS TABLE (office_id uuid, users bigint, storage_bytes bigint, last_login_at timestamptz)
            LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$ {STATS} $$""",
        "REVOKE ALL ON FUNCTION platform_office_stats() FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION platform_office_stats() TO {platform}",
        f"GRANT INSERT ON trial_requests TO {app}",
    ]


def upgrade() -> None:
    op.add_column("offices", sa.Column("ends_on", sa.Date(), nullable=True))
    when = sa.DateTime(timezone=True)
    op.create_table(
        "platform_owners",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("code_secret", sa.String(64), nullable=False),
        sa.Column("last_code_step", sa.BigInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("failed_login_count", sa.Integer(), nullable=False),
        sa.Column("locked_until", when, nullable=True),
        sa.Column("last_login_at", when, nullable=True),
        sa.Column("created_at", when, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_owners")),
        sa.UniqueConstraint("email", name=op.f("uq_platform_owners_email")),
    )
    op.create_table(
        "platform_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", when, nullable=False),
        sa.Column("expires_at", when, nullable=False),
        sa.Column("revoked_at", when, nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["platform_owners.id"],
                                name=op.f("fk_platform_sessions_owner_id_platform_owners")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_platform_sessions_token_hash")),
    )
    op.create_index(op.f("ix_platform_sessions_owner_id"), "platform_sessions", ["owner_id"])
    op.create_table(
        "trial_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("office_name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(50), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("team_size", sa.String(10), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("office_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", when, nullable=False),
        sa.Column("decided_at", when, nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trial_requests")),
    )
    op.create_index("ix_trial_requests_status_created_at", "trial_requests", ["status", "created_at"])
    op.create_table(
        "platform_log",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("at", when, nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("office_id", sa.Uuid(), nullable=True),
        sa.Column("details", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["platform_owners.id"],
                                name=op.f("fk_platform_log_owner_id_platform_owners")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_log")),
    )
    op.create_index(op.f("ix_platform_log_at"), "platform_log", ["at"])
    if op.get_bind().dialect.name == "postgresql":
        for statement in statements(op.get_bind().engine.url.database):
            op.execute(statement)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        platform = role(op.get_bind().engine.url.database, "platform")
        op.execute("DROP FUNCTION IF EXISTS platform_office_stats()")
        op.execute("DROP POLICY IF EXISTS every_office ON offices")
        op.execute(f"REVOKE ALL ON offices, users, lists, audit FROM {platform}")
        op.execute(f"REVOKE ALL ON FUNCTION office_of_email(text) FROM {platform}")
        op.execute(f"REVOKE USAGE ON SCHEMA public FROM {platform}")
    for table in ("platform_log", "platform_sessions", "trial_requests", "platform_owners"):
        op.drop_table(table)
    with op.batch_alter_table("offices") as batch:
        batch.drop_column("ends_on")
