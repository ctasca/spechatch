"""Add current_version and version_updated_at columns to projects.

Revision ID: 0008_project_version
Revises: 0007_webhook_templates
Create Date: 2026-12-02 12:08:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0008_project_version"
down_revision: str | None = "0007_webhook_templates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    projects_table = prefixed_table_name("projects")
    op.add_column(
        projects_table,
        sa.Column("current_version", sa.String(length=64), nullable=True),
    )
    op.add_column(
        projects_table,
        sa.Column("version_updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    projects_table = prefixed_table_name("projects")
    with op.batch_alter_table(projects_table) as batch_op:
        batch_op.drop_column("version_updated_at")
        batch_op.drop_column("current_version")
