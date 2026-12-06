"""Add org_agent_packs table for the Incubator Org Pack Registry (000063).

Revision ID: 0009_org_agent_packs
Revises: 0008_project_version
Create Date: 2026-12-06 12:46:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0009_org_agent_packs"
down_revision: str | None = "0008_project_version"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    table = prefixed_table_name("org_agent_packs")
    op.create_table(
        table,
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("files_json", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("published_by", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", "version", name="uq_org_agent_pack_name_version"),
    )
    op.create_index(f"ix_{table}_name", table, ["name"], unique=False)


def downgrade() -> None:
    table = prefixed_table_name("org_agent_packs")
    op.drop_index(f"ix_{table}_name", table_name=table)
    op.drop_table(table)
