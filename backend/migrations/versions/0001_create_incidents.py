"""create incidents

Revision ID: 0001
Revises: None
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "incidents",
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=32), server_default='open', nullable=False),
        sa.Column('severity', sa.String(length=32), server_default='medium', nullable=False),
        sa.Column('source', sa.String(length=100), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint('length(trim(severity)) > 0', name=op.f('ck_incidents_severity_not_blank')),
        sa.CheckConstraint('length(trim(source)) > 0', name=op.f('ck_incidents_source_not_blank')),
        sa.CheckConstraint('length(trim(status)) > 0', name=op.f('ck_incidents_status_not_blank')),
        sa.CheckConstraint('length(trim(title)) > 0', name=op.f('ck_incidents_title_not_blank')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_incidents'))
    )


def downgrade() -> None:
    op.drop_table('incidents')
