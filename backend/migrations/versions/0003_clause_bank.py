"""clause bank: fallback wording with approvers, red lines, guidance, starter source

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-02
"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('clause_library', schema=None) as b:
        b.add_column(sa.Column('fallbacks', sa.JSON(), nullable=True))
        b.add_column(sa.Column('red_lines', sa.JSON(), nullable=True))
        b.add_column(sa.Column('guidance', sa.Text(), nullable=False, server_default=''))
        b.add_column(sa.Column('source', sa.String(length=40), nullable=False, server_default=''))
    # existing "alternative wording" becomes fallback wording that the Head of Legal signs off
    conn = op.get_bind()
    fb_param = "CAST(:fb AS JSON)" if conn.dialect.name == "postgresql" else ":fb"
    rows = conn.execute(sa.text("SELECT id, alternative_wording FROM clause_library")).fetchall()
    for rid, alts in rows:
        if isinstance(alts, str):
            alts = json.loads(alts or "[]")
        fb = [{"text": a, "approver": "Head of Legal", "note": ""} for a in (alts or [])]
        conn.execute(sa.text(f"UPDATE clause_library SET fallbacks = {fb_param}, red_lines = '[]' WHERE id = :id"),
                     {"fb": json.dumps(fb), "id": rid})


def downgrade() -> None:
    with op.batch_alter_table('clause_library', schema=None) as b:
        b.drop_column('source')
        b.drop_column('guidance')
        b.drop_column('red_lines')
        b.drop_column('fallbacks')
