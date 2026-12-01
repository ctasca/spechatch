"""Add payload_format to project_webhooks and webhook_deliveries audit table.

Revision ID: 0006_webhook_deliveries
Revises: 0005_project_settings
Create Date: 2026-12-01 13:29:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0006_webhook_deliveries"
down_revision: str | None = "0005_project_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    webhooks_table = prefixed_table_name("project_webhooks")
    deliveries_table = prefixed_table_name("webhook_deliveries")

    op.add_column(
        webhooks_table,
        sa.Column(
            "payload_format",
            sa.String(length=32),
            nullable=False,
            server_default="json",
        ),
    )

    op.create_table(
        deliveries_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("webhook_id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("event", sa.String(length=64), nullable=False),
        sa.Column("spec_id", sa.String(length=64), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("error", sa.String(length=512), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        f"ix_{deliveries_table}_webhook_id",
        deliveries_table,
        ["webhook_id"],
        unique=False,
    )
    op.create_index(
        f"ix_{deliveries_table}_project_id",
        deliveries_table,
        ["project_id"],
        unique=False,
    )


def downgrade() -> None:
    webhooks_table = prefixed_table_name("project_webhooks")
    deliveries_table = prefixed_table_name("webhook_deliveries")

    op.drop_index(f"ix_{deliveries_table}_project_id", table_name=deliveries_table)
    op.drop_index(f"ix_{deliveries_table}_webhook_id", table_name=deliveries_table)
    op.drop_table(deliveries_table)

    with op.batch_alter_table(webhooks_table) as batch_op:
        batch_op.drop_column("payload_format")
