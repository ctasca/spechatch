"""Add normalized spec_links table for external tracker/PR/doc links (E-0008 / 000116).

Revision ID: 0012_spec_links
Revises: 0011_spec_closed_reason
Create Date: 2026-12-21 13:14:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0012_spec_links"
down_revision: str | None = "0011_spec_closed_reason"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    table = prefixed_table_name("spec_links")
    projects_table = prefixed_table_name("projects")
    op.create_table(
        table,
        sa.Column("id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.String(length=64),
            sa.ForeignKey(f"{projects_table}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("spec_id", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="custom"),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default="custom"),
        sa.Column("ref", sa.String(length=128), nullable=False),
        sa.Column("url", sa.String(length=512), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("relation", sa.String(length=32), nullable=False, server_default="tracks"),
        sa.Column("created_by", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "spec_id", "url", name="uq_spec_links_project_spec_url"),
    )
    op.create_index(f"ix_{table}_project_id", table, ["project_id"], unique=False)
    op.create_index(f"ix_{table}_spec_id", table, ["spec_id"], unique=False)
    op.create_index(
        f"ix_{table}_project_provider_ref",
        table,
        ["project_id", "provider", "ref"],
        unique=False,
    )


def downgrade() -> None:
    table = prefixed_table_name("spec_links")
    op.drop_index(f"ix_{table}_project_provider_ref", table_name=table)
    op.drop_index(f"ix_{table}_spec_id", table_name=table)
    op.drop_index(f"ix_{table}_project_id", table_name=table)
    op.drop_table(table)
