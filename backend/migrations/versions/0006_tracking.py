"""obligations, renewal/amendment review cycles, objections, and approval rounds

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-11
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _base() -> list:
    return [sa.Column('id', sa.Uuid(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('agreement_id', sa.Uuid(), nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['agreement_id'], ['agreements.id'], ondelete='CASCADE')]


def _index(table: str, *cols: str) -> None:
    for c in ('agreement_id', 'created_at', *cols):
        op.create_index(f'ix_{table}_{c}', table, [c], unique=False)


def upgrade() -> None:
    op.add_column('approval_tasks', sa.Column('round', sa.Integer(), nullable=False, server_default='1'))
    op.create_table(
        'obligations', *_base(),
        sa.Column('version_id', sa.Uuid(), nullable=True),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('party', sa.String(length=20), nullable=False),
        sa.Column('clause_ref', sa.String(length=40), nullable=True),
        sa.Column('source_text', sa.Text(), nullable=False),
        sa.Column('owner_id', sa.Uuid(), nullable=True),
        sa.Column('due_date', sa.Date(), nullable=True),
        sa.Column('recurrence', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('origin', sa.String(length=20), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('last_done_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_done_by', sa.String(length=160), nullable=False),
        sa.ForeignKeyConstraint(['version_id'], ['agreement_versions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='SET NULL'),
    )
    _index('obligations', 'owner_id', 'due_date', 'status')
    op.create_table(
        'review_cycles', *_base(),
        sa.Column('cycle_number', sa.Integer(), nullable=False),
        sa.Column('reason', sa.String(length=20), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('base_version_id', sa.Uuid(), nullable=True),
        sa.Column('dates_before', sa.JSON(), nullable=False),
        sa.Column('new_expiry_date', sa.Date(), nullable=True),
        sa.Column('opened_by_name', sa.String(length=160), nullable=False),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_by_name', sa.String(length=160), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('closing_note', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['base_version_id'], ['agreement_versions.id'], ondelete='SET NULL'),
    )
    _index('review_cycles', 'status')
    op.create_table(
        'objections', *_base(),
        sa.Column('version_id', sa.Uuid(), nullable=True),
        sa.Column('comment_id', sa.Uuid(), nullable=True),
        sa.Column('clause_ref', sa.String(length=40), nullable=True),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('source', sa.String(length=20), nullable=False),
        sa.Column('step_name', sa.String(length=120), nullable=False),
        sa.Column('raised_by', sa.Uuid(), nullable=True),
        sa.Column('raised_by_name', sa.String(length=160), nullable=False),
        sa.Column('department', sa.String(length=60), nullable=True),
        sa.Column('owner_id', sa.Uuid(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('decision_note', sa.Text(), nullable=False),
        sa.Column('decided_by_name', sa.String(length=160), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('discussion', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['version_id'], ['agreement_versions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['comment_id'], ['word_comments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['raised_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='SET NULL'),
    )
    _index('objections', 'comment_id', 'raised_by', 'owner_id', 'status')


def downgrade() -> None:
    op.drop_table('objections')
    op.drop_table('review_cycles')
    op.drop_table('obligations')
    op.drop_column('approval_tasks', 'round')
