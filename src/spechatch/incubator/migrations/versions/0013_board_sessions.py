"""Add board_sessions table for project-scoped Spec Board tickets & cookies (E-0009 / 000121).

Revision ID: 0013_board_sessions
Revises: 0012_spec_links
Create Date: 2026-12-22 12:34:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0013_board_sessions"
down_revision: str | None = "0012_spec_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    table = prefixed_table_name("board_sessions")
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
        sa.Column("principal_id", sa.String(length=128), nullable=False),
        sa.Column("principal_username", sa.String(length=128), nullable=False),
        sa.Column("ticket_hash", sa.String(length=64), nullable=True),
        sa.Column("ticket_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("session_hash", sa.String(length=64), nullable=True),
        sa.Column("session_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("session_ttl_seconds", sa.Integer(), nullable=False, server_default="7200"),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(f"ix_{table}_project_id", table, ["project_id"], unique=False)
    op.create_index(f"uq_{table}_ticket_hash", table, ["ticket_hash"], unique=True)
    op.create_index(f"uq_{table}_session_hash", table, ["session_hash"], unique=True)


def downgrade() -> None:
    table = prefixed_table_name("board_sessions")
    op.drop_index(f"uq_{table}_session_hash", table_name=table)
    op.drop_index(f"uq_{table}_ticket_hash", table_name=table)
    op.drop_index(f"ix_{table}_project_id", table_name=table)
    op.drop_table(table)
