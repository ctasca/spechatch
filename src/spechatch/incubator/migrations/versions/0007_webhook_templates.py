"""Add payload_template column to project_webhooks for custom local templates.

Revision ID: 0007_webhook_templates
Revises: 0006_webhook_deliveries
Create Date: 2026-12-01 15:04:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0007_webhook_templates"
down_revision: str | None = "0006_webhook_deliveries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    webhooks_table = prefixed_table_name("project_webhooks")
    op.add_column(
        webhooks_table,
        sa.Column("payload_template", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    webhooks_table = prefixed_table_name("project_webhooks")
    with op.batch_alter_table(webhooks_table) as batch_op:
        batch_op.drop_column("payload_template")
