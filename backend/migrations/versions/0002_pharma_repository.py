"""pharma repository: document family and pharma tags, brand master list, document links, signed copies

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-01
"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_DEFAULT_TYPES = ["Vendor Agreement", "Service Agreement", "NDA", "Procurement Agreement",
                     "Distribution Agreement", "Logistics Agreement", "Other"]


def upgrade() -> None:
    with op.batch_alter_table('agreements', schema=None) as b:
        b.add_column(sa.Column('document_family', sa.String(length=60), nullable=True))
        b.add_column(sa.Column('brands', sa.JSON(), nullable=True))
        b.add_column(sa.Column('molecule', sa.String(length=200), nullable=False, server_default=''))
        b.add_column(sa.Column('therapy_area', sa.String(length=80), nullable=True))
        b.add_column(sa.Column('plant', sa.String(length=120), nullable=True))
        b.add_column(sa.Column('counterparty_role', sa.String(length=60), nullable=True))
        b.create_index(b.f('ix_agreements_document_family'), ['document_family'], unique=False)
        b.create_index(b.f('ix_agreements_therapy_area'), ['therapy_area'], unique=False)
        b.create_index(b.f('ix_agreements_plant'), ['plant'], unique=False)
        b.create_index(b.f('ix_agreements_counterparty_role'), ['counterparty_role'], unique=False)
    with op.batch_alter_table('agreement_versions', schema=None) as b:
        b.add_column(sa.Column('is_signed_copy', sa.Boolean(), nullable=False, server_default=sa.false()))

    op.create_table('brands',
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('molecule', sa.String(length=200), nullable=False),
        sa.Column('therapy_area', sa.String(length=80), nullable=True),
        sa.Column('source', sa.String(length=160), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('is_demo', sa.Boolean(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'))
    with op.batch_alter_table('brands', schema=None) as b:
        b.create_index(b.f('ix_brands_name'), ['name'], unique=True)
        b.create_index(b.f('ix_brands_created_at'), ['created_at'], unique=False)

    op.create_table('agreement_links',
        sa.Column('source_id', sa.Uuid(), nullable=False),
        sa.Column('target_id', sa.Uuid(), nullable=False),
        sa.Column('relation', sa.String(length=40), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['source_id'], ['agreements.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['target_id'], ['agreements.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('source_id', 'target_id', 'relation'))
    with op.batch_alter_table('agreement_links', schema=None) as b:
        b.create_index(b.f('ix_agreement_links_source_id'), ['source_id'], unique=False)
        b.create_index(b.f('ix_agreement_links_target_id'), ['target_id'], unique=False)
        b.create_index(b.f('ix_agreement_links_created_at'), ['created_at'], unique=False)

    # Existing rows: empty brand lists, and the family that matches their type.
    from app.services.taxonomy import TYPE_FAMILY, TYPE_ROLE
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE agreements SET brands = :b WHERE brands IS NULL"), {"b": "[]"})
    for t, fam in TYPE_FAMILY.items():
        conn.execute(sa.text("UPDATE agreements SET document_family = :f WHERE agreement_type = :t"), {"f": fam, "t": t})
    for t, role in TYPE_ROLE.items():
        conn.execute(sa.text("UPDATE agreements SET counterparty_role = :r WHERE agreement_type = :t AND counterparty_role IS NULL"),
                     {"r": role, "t": t})
    # A saved copy of the old six-type list would hide the new pharma types. Drop it only if nobody changed it.
    row = conn.execute(sa.text("SELECT value FROM system_settings WHERE key = 'agreement.types'")).first()
    if row is not None:
        val = row[0] if not isinstance(row[0], str) else json.loads(row[0])
        if val == OLD_DEFAULT_TYPES:
            conn.execute(sa.text("DELETE FROM system_settings WHERE key = 'agreement.types'"))


def downgrade() -> None:
    op.drop_table('agreement_links')
    op.drop_table('brands')
    with op.batch_alter_table('agreement_versions', schema=None) as b:
        b.drop_column('is_signed_copy')
    with op.batch_alter_table('agreements', schema=None) as b:
        for ix in ('counterparty_role', 'plant', 'therapy_area', 'document_family'):
            b.drop_index(b.f(f'ix_agreements_{ix}'))
        for col in ('counterparty_role', 'plant', 'therapy_area', 'molecule', 'brands', 'document_family'):
            b.drop_column(col)
