"""Add closed_reason column to spec_ledger for wont_fix/abandoned/deferred rationale (000109).

Revision ID: 0011_spec_closed_reason
Revises: 0010_decisions_ledger
Create Date: 2026-12-19 10:48:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0011_spec_closed_reason"
down_revision: str | None = "0010_decisions_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    ledger_table = prefixed_table_name("spec_ledger")
    op.add_column(
        ledger_table,
        sa.Column("closed_reason", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    ledger_table = prefixed_table_name("spec_ledger")
    with op.batch_alter_table(ledger_table) as batch_op:
        batch_op.drop_column("closed_reason")
