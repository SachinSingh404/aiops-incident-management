"""add AI analysis fields to investigations

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("investigations", sa.Column("ai_status", sa.String(length=32), server_default="not_requested", nullable=False))
    op.add_column("investigations", sa.Column("ai_analysis", sa.Text(), nullable=True))


def downgrade() -> None:
    # Batch mode rebuilds the table on older SQLite versions, which do not
    # support ALTER TABLE ... DROP COLUMN. PostgreSQL retains its native path.
    with op.batch_alter_table("investigations") as batch_op:
        batch_op.drop_column("ai_analysis")
        batch_op.drop_column("ai_status")
