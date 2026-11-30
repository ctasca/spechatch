"""Add project_settings table for DB-authoritative per-project governance settings.

Revision ID: 0005_project_settings
Revises: 0004_health_and_webhooks
Create Date: 2026-11-28 12:35:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0005_project_settings"
down_revision: str | None = "0004_health_and_webhooks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_mysql() -> bool:
    return op.get_context().dialect.name in ("mysql", "mariadb")


def upgrade() -> None:
    settings_table = prefixed_table_name("project_settings")
    phases_default = None if _is_mysql() else '["plan", "implement"]'

    op.create_table(
        settings_table,
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column(
            "enforcement_mode", sa.String(length=32), nullable=False, server_default="strict"
        ),
        sa.Column("require_human_approval", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "required_approval_phases_json",
            sa.Text(),
            nullable=False,
            server_default=phases_default,
        ),
        sa.Column(
            "require_tests_for_complete", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column("default_lease_ttl_seconds", sa.Integer(), nullable=False, server_default="1800"),
        sa.Column("max_lease_ttl_seconds", sa.Integer(), nullable=False, server_default="7200"),
        sa.Column("active_constitution_hash", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("project_id"),
    )


def downgrade() -> None:
    settings_table = prefixed_table_name("project_settings")
    op.drop_table(settings_table)
