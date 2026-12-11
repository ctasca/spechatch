"""Add decisions ledger table for synced architectural decisions (000074).

Revision ID: 0010_decisions_ledger
Revises: 0009_org_agent_packs
Create Date: 2026-12-11 11:16:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0010_decisions_ledger"
down_revision: str | None = "0009_org_agent_packs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    table = prefixed_table_name("decisions")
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
        sa.Column("decision_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("choice", sa.String(length=1024), nullable=False),
        sa.Column("rejected_json", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("scope_json", sa.Text(), nullable=False),
        sa.Column("specs_json", sa.Text(), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=True),
        sa.Column("authors_json", sa.Text(), nullable=False),
        sa.Column("superseded_by", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="standalone"),
        sa.Column("file_path", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "decision_id", name="uq_decisions_project_decision_id"),
    )
    op.create_index(f"ix_{table}_project_id", table, ["project_id"], unique=False)
    op.create_index(f"ix_{table}_decision_id", table, ["decision_id"], unique=False)
    op.create_index(f"ix_{table}_status", table, ["status"], unique=False)


def downgrade() -> None:
    table = prefixed_table_name("decisions")
    op.drop_index(f"ix_{table}_status", table_name=table)
    op.drop_index(f"ix_{table}_decision_id", table_name=table)
    op.drop_index(f"ix_{table}_project_id", table_name=table)
    op.drop_table(table)
