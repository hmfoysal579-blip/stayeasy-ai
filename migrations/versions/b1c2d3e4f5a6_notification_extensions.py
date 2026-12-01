"""notification extensions (Phase 9.3)

Revision ID: b1c2d3e4f5a6
Revises: f1a2b3c4d5e6
Create Date: 2026-11-20
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'b1c2d3e4f5a6'
down_revision: Union[str, None] = 'f1a2b3c4d5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('notifications', schema=None) as batch_op:
        batch_op.alter_column('recipient_user_id', existing_type=sa.Integer(), nullable=True)
        batch_op.add_column(sa.Column('role', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('priority', sa.String(length=20), nullable=False, server_default='normal'))
        batch_op.add_column(sa.Column('link', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('read_at', sa.DateTime(), nullable=True))
        batch_op.create_index('ix_notifications_hotel_role', ['hotel_id', 'role'], unique=False)
        batch_op.create_index(batch_op.f('ix_notifications_role'), ['role'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('notifications', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_notifications_role'))
        batch_op.drop_index('ix_notifications_hotel_role')
        batch_op.drop_column('read_at')
        batch_op.drop_column('link')
        batch_op.drop_column('priority')
        batch_op.drop_column('role')
        # recipient_user_id stays nullable on downgrade — no data loss risk
