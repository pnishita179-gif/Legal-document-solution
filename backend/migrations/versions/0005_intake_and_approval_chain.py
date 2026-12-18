"""contract requests (intake) and the approval chain (finance, business owner, Legal Head final approval)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'approval_tasks',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('agreement_id', sa.Uuid(), nullable=False),
        sa.Column('version_id', sa.Uuid(), nullable=True),
        sa.Column('step_name', sa.String(length=120), nullable=False),
        sa.Column('approver_role', sa.String(length=60), nullable=False),
        sa.Column('approver_id', sa.Uuid(), nullable=True),
        sa.Column('order_index', sa.Integer(), nullable=False),
        sa.Column('is_final', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('decided_by', sa.Uuid(), nullable=True),
        sa.Column('decided_by_name', sa.String(length=160), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('comment', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['agreement_id'], ['agreements.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['version_id'], ['agreement_versions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['approver_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['decided_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    for col in ('agreement_id', 'version_id', 'approver_id', 'status', 'created_at'):
        op.create_index(f'ix_approval_tasks_{col}', 'approval_tasks', [col], unique=False)

    op.create_table(
        'contract_requests',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('request_code', sa.String(length=32), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('contract_type', sa.String(length=60), nullable=False),
        sa.Column('counterparty', sa.String(length=255), nullable=False),
        sa.Column('our_entity', sa.String(length=255), nullable=False),
        sa.Column('contract_value', sa.Float(), nullable=True),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('value_not_applicable', sa.Boolean(), nullable=False),
        sa.Column('purpose', sa.Text(), nullable=False),
        sa.Column('jurisdiction', sa.String(length=120), nullable=False),
        sa.Column('required_by', sa.Date(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('requester_id', sa.Uuid(), nullable=True),
        sa.Column('department_id', sa.Uuid(), nullable=True),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('legal_note', sa.Text(), nullable=False),
        sa.Column('handled_by', sa.Uuid(), nullable=True),
        sa.Column('handled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('agreement_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['requester_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['handled_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['agreement_id'], ['agreements.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_contract_requests_request_code', 'contract_requests', ['request_code'], unique=True)
    for col in ('status', 'requester_id', 'department_id', 'agreement_id', 'created_at'):
        op.create_index(f'ix_contract_requests_{col}', 'contract_requests', [col], unique=False)


def downgrade() -> None:
    op.drop_table('contract_requests')
    op.drop_table('approval_tasks')
