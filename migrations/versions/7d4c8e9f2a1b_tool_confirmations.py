"""tool confirmations (Phase 7.4)

Revision ID: 7d4c8e9f2a1b
Revises: 0ee131282646
Create Date: 2026-11-14

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7d4c8e9f2a1b'
down_revision: Union[str, None] = '0ee131282646'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'tool_confirmations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('hotel_id', sa.Integer(), nullable=True),
        sa.Column('tool_name', sa.String(length=64), nullable=False),
        sa.Column('arguments_json', sa.Text(), nullable=False),
        sa.Column('summary_json', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
        sa.Column('decided_at', sa.DateTime(), nullable=True),
        sa.Column('executed_at', sa.DateTime(), nullable=True),
        sa.Column('result_json', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('tool_confirmations', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_tool_confirmations_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_tool_confirmations_user_id'), ['user_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_tool_confirmations_hotel_id'), ['hotel_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_tool_confirmations_tool_name'), ['tool_name'], unique=False)
        batch_op.create_index(batch_op.f('ix_tool_confirmations_status'), ['status'], unique=False)
        batch_op.create_index('ix_tool_confirmations_user_status', ['user_id', 'status'], unique=False)
        batch_op.create_index('ix_tool_confirmations_status_expires', ['status', 'expires_at'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('tool_confirmations', schema=None) as batch_op:
        batch_op.drop_index('ix_tool_confirmations_status_expires')
        batch_op.drop_index('ix_tool_confirmations_user_status')
        batch_op.drop_index(batch_op.f('ix_tool_confirmations_status'))
        batch_op.drop_index(batch_op.f('ix_tool_confirmations_tool_name'))
        batch_op.drop_index(batch_op.f('ix_tool_confirmations_hotel_id'))
        batch_op.drop_index(batch_op.f('ix_tool_confirmations_user_id'))
        batch_op.drop_index(batch_op.f('ix_tool_confirmations_id'))
    op.drop_table('tool_confirmations')
