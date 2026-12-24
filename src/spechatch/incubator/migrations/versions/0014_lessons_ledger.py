"""Add lessons table for Incubator retrospective Lessons Learned (LL-*) sync (E-0010 / 000134).

Revision ID: 0014_lessons_ledger
Revises: 0013_board_sessions
Create Date: 2026-12-24 09:25:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0014_lessons_ledger"
down_revision: str | None = "0013_board_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    table = prefixed_table_name("lessons")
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
        sa.Column("lesson_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("severity", sa.String(length=32), nullable=False, server_default="medium"),
        sa.Column("source_spec", sa.String(length=64), nullable=True),
        sa.Column("scope_json", sa.Text(), nullable=False),
        sa.Column("tags_json", sa.Text(), nullable=False),
        sa.Column("error_signature", sa.String(length=512), nullable=True),
        sa.Column("promoted_to", sa.String(length=256), nullable=True),
        sa.Column("version", sa.String(length=64), nullable=True),
        sa.Column("authors_json", sa.Text(), nullable=False),
        sa.Column("file_path", sa.String(length=512), nullable=True),
        sa.Column("org_wide", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "lesson_id", name="uq_lessons_project_lesson_id"),
    )
    op.create_index(f"ix_{table}_project_id", table, ["project_id"], unique=False)
    op.create_index(f"ix_{table}_lesson_id", table, ["lesson_id"], unique=False)
    op.create_index(f"ix_{table}_status", table, ["status"], unique=False)
    op.create_index(f"ix_{table}_severity", table, ["severity"], unique=False)


def downgrade() -> None:
    table = prefixed_table_name("lessons")
    op.drop_index(f"ix_{table}_severity", table_name=table)
    op.drop_index(f"ix_{table}_status", table_name=table)
    op.drop_index(f"ix_{table}_lesson_id", table_name=table)
    op.drop_index(f"ix_{table}_project_id", table_name=table)
    op.drop_table(table)
