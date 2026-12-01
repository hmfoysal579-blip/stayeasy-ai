"""guest requests (Phase 8.5)

Revision ID: d1e2f3a4b5c6
Revises: c3d4e5f6a7b8
Create Date: 2026-11-17
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        'guest_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('hotel_id', sa.Integer(), nullable=False),
        sa.Column('room_id', sa.Integer(), nullable=False),
        sa.Column('department', sa.String(length=32), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('reply_message', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id']),
        sa.ForeignKeyConstraint(['room_id'], ['rooms.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('guest_requests', schema=None) as batch_op:
        batch_op.create_index('ix_guest_requests_hotel_dept', ['hotel_id', 'department'], unique=False)
        batch_op.create_index(batch_op.f('ix_guest_requests_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_guest_requests_hotel_id'), ['hotel_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_guest_requests_room_id'), ['room_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_guest_requests_department'), ['department'], unique=False)
        batch_op.create_index('ix_guest_requests_status', ['status'], unique=False)

def downgrade() -> None:
    with op.batch_alter_table('guest_requests', schema=None) as batch_op:
        batch_op.drop_index('ix_guest_requests_status')
        batch_op.drop_index(batch_op.f('ix_guest_requests_department'))
        batch_op.drop_index(batch_op.f('ix_guest_requests_room_id'))
        batch_op.drop_index(batch_op.f('ix_guest_requests_hotel_id'))
        batch_op.drop_index(batch_op.f('ix_guest_requests_id'))
        batch_op.drop_index('ix_guest_requests_hotel_dept')
    op.drop_table('guest_requests')
