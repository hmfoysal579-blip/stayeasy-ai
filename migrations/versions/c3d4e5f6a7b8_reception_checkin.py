"""reception check-in/check-out columns (Phase 8.1)

Revision ID: c3d4e5f6a7b8
Revises: a1b2c3d4e5f6
Create Date: 2026-11-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('reservations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('checked_in_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('checked_out_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('checked_in_by_user_id', sa.Integer(), nullable=True))
        batch_op.create_index('ix_reservations_checked_in_at', ['checked_in_at'], unique=False)
        batch_op.create_index('ix_reservations_checked_out_at', ['checked_out_at'], unique=False)
        batch_op.create_index('ix_reservations_checked_in_by_user_id', ['checked_in_by_user_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('reservations', schema=None) as batch_op:
        batch_op.drop_index('ix_reservations_checked_in_by_user_id')
        batch_op.drop_index('ix_reservations_checked_out_at')
        batch_op.drop_index('ix_reservations_checked_in_at')
        batch_op.drop_column('checked_in_by_user_id')
        batch_op.drop_column('checked_out_at')
        batch_op.drop_column('checked_in_at')
