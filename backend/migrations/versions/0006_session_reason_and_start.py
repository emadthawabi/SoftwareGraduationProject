"""why a login session ended, and when its login started

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Sessions already ended get no reason: they are treated as not rotated.
    op.add_column("auth_sessions", sa.Column("revoked_reason", sa.String(20), nullable=True))
    op.add_column("auth_sessions", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE auth_sessions SET started_at = created_at")
    with op.batch_alter_table("auth_sessions") as batch:  # batch: SQLite cannot alter a column
        batch.alter_column("started_at", existing_type=sa.DateTime(timezone=True), nullable=False,
                           server_default=sa.text("CURRENT_TIMESTAMP"))  # now() fails on SQLite


def downgrade() -> None:
    with op.batch_alter_table("auth_sessions") as batch:
        batch.drop_column("started_at")
        batch.drop_column("revoked_reason")
