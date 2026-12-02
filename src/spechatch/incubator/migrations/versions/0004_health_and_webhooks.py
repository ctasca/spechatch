"""Add spec health/regression columns on spec_ledger and project_webhooks table.

Revision ID: 0004_health_and_webhooks
Revises: 0003_coordination_and_events
Create Date: 2026-11-28 10:49:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0004_health_and_webhooks"
down_revision: str | None = "0003_coordination_and_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_mysql() -> bool:
    return op.get_context().dialect.name in ("mysql", "mariadb")


def upgrade() -> None:
    ledger_table = prefixed_table_name("spec_ledger")
    webhooks_table = prefixed_table_name("project_webhooks")
    events_default = None if _is_mysql() else "[]"

    # 1. Extend spec_ledger with live CI health & regression attribution fields
    with op.batch_alter_table(ledger_table) as batch_op:
        batch_op.add_column(
            sa.Column("health", sa.String(length=32), nullable=False, server_default="untested")
        )
        batch_op.add_column(
            sa.Column("last_regression_commit", sa.String(length=64), nullable=True)
        )
        batch_op.add_column(
            sa.Column("last_regression_branch", sa.String(length=128), nullable=True)
        )
        batch_op.add_column(sa.Column("last_regression_test", sa.Text(), nullable=True))

    # 2. project_webhooks (filtered actionable notifications with optional HMAC signing)
    op.create_table(
        webhooks_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("url", sa.String(length=512), nullable=False),
        sa.Column("events_json", sa.Text(), nullable=False, server_default=events_default),
        sa.Column("secret", sa.String(length=256), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(f"ix_{webhooks_table}_project_id", webhooks_table, ["project_id"], unique=False)


def downgrade() -> None:
    ledger_table = prefixed_table_name("spec_ledger")
    webhooks_table = prefixed_table_name("project_webhooks")

    op.drop_index(f"ix_{webhooks_table}_project_id", table_name=webhooks_table)
    op.drop_table(webhooks_table)

    with op.batch_alter_table(ledger_table) as batch_op:
        batch_op.drop_column("last_regression_test")
        batch_op.drop_column("last_regression_branch")
        batch_op.drop_column("last_regression_commit")
        batch_op.drop_column("health")
