"""Add estimate column to spec_ledger for Fibonacci complexity points (E-0011 / 000146).

Revision ID: 0015_spec_estimate
Revises: 0014_lessons_ledger
Create Date: 2026-12-26 12:45:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0015_spec_estimate"
down_revision: str | None = "0014_lessons_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    ledger_table = prefixed_table_name("spec_ledger")
    op.add_column(
        ledger_table,
        sa.Column("estimate", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    ledger_table = prefixed_table_name("spec_ledger")
    with op.batch_alter_table(ledger_table) as batch_op:
        batch_op.drop_column("estimate")
