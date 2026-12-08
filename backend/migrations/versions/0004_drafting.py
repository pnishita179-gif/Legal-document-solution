"""drafting: record of contracts created in Lexora from a template and the clause bank

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'agreement_drafts',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('agreement_id', sa.Uuid(), nullable=False),
        sa.Column('version_id', sa.Uuid(), nullable=True),
        sa.Column('template_key', sa.String(length=60), nullable=False),
        sa.Column('template_title', sa.String(length=200), nullable=False),
        sa.Column('answers', sa.JSON(), nullable=True),
        sa.Column('sections', sa.JSON(), nullable=True),
        sa.Column('approvals_needed', sa.JSON(), nullable=True),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['agreement_id'], ['agreements.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['version_id'], ['agreement_versions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_agreement_drafts_agreement_id', 'agreement_drafts', ['agreement_id'], unique=True)
    op.create_index('ix_agreement_drafts_created_at', 'agreement_drafts', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_agreement_drafts_created_at', table_name='agreement_drafts')
    op.drop_index('ix_agreement_drafts_agreement_id', table_name='agreement_drafts')
    op.drop_table('agreement_drafts')
