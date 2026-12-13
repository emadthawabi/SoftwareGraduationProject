"""exec original case number

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-13 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("execs", sa.Column("original_case_no", sa.String(length=50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("execs") as batch:
        batch.drop_column("original_case_no")
