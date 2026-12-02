"""Add coordination columns on spec_ledger plus spec_approvals and spec_revisions tables.

Revision ID: 0003_coordination_and_events
Revises: 0002_ledger_and_counters
Create Date: 2026-11-27 16:46:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0003_coordination_and_events"
down_revision: str | None = "0002_ledger_and_counters"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_mysql() -> bool:
    return op.get_context().dialect.name in ("mysql", "mariadb")


def upgrade() -> None:
    ledger_table = prefixed_table_name("spec_ledger")
    approvals_table = prefixed_table_name("spec_approvals")
    revisions_table = prefixed_table_name("spec_revisions")
    is_mysql = _is_mysql()
    text_list_default = None if is_mysql else "[]"

    # 1. Extend spec_ledger with DAG, living revision, soft lease, and constitution hash columns
    if is_mysql:
        op.add_column(ledger_table, sa.Column("depends_on_json", sa.Text(), nullable=True))
        op.execute(
            sa.text(
                f"UPDATE {ledger_table} SET depends_on_json = '[]' WHERE depends_on_json IS NULL"
            )
        )
        op.alter_column(
            ledger_table,
            "depends_on_json",
            existing_type=sa.Text(),
            nullable=False,
        )
        op.add_column(
            ledger_table, sa.Column("rev", sa.Integer(), nullable=False, server_default="1")
        )
        op.add_column(ledger_table, sa.Column("claimed_by", sa.String(length=128), nullable=True))
        op.add_column(
            ledger_table, sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True)
        )
        op.add_column(
            ledger_table, sa.Column("constitution_hash", sa.String(length=64), nullable=True)
        )
    else:
        with op.batch_alter_table(ledger_table) as batch_op:
            batch_op.add_column(
                sa.Column("depends_on_json", sa.Text(), nullable=False, server_default="[]")
            )
            batch_op.add_column(sa.Column("rev", sa.Integer(), nullable=False, server_default="1"))
            batch_op.add_column(sa.Column("claimed_by", sa.String(length=128), nullable=True))
            batch_op.add_column(
                sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True)
            )
            batch_op.add_column(sa.Column("constitution_hash", sa.String(length=64), nullable=True))

    # 2. spec_approvals (immutable human checkpoint sign-offs)
    op.create_table(
        approvals_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("spec_id", sa.String(length=64), nullable=False),
        sa.Column("phase", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("actor_username", sa.String(length=128), nullable=False),
        sa.Column("actor_type", sa.String(length=32), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("constitution_hash", sa.String(length=64), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        f"ix_{approvals_table}_project_id", approvals_table, ["project_id"], unique=False
    )
    op.create_index(f"ix_{approvals_table}_spec_id", approvals_table, ["spec_id"], unique=False)

    # 3. spec_revisions (living spec revision history + Change Deltas)
    op.create_table(
        revisions_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("spec_id", sa.String(length=64), nullable=False),
        sa.Column("rev", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("delta_added_json", sa.Text(), nullable=False, server_default=text_list_default),
        sa.Column(
            "delta_modified_json", sa.Text(), nullable=False, server_default=text_list_default
        ),
        sa.Column(
            "delta_removed_json", sa.Text(), nullable=False, server_default=text_list_default
        ),
        sa.Column("previous_content_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        f"ix_{revisions_table}_project_id", revisions_table, ["project_id"], unique=False
    )
    op.create_index(f"ix_{revisions_table}_spec_id", revisions_table, ["spec_id"], unique=False)


def downgrade() -> None:
    ledger_table = prefixed_table_name("spec_ledger")
    approvals_table = prefixed_table_name("spec_approvals")
    revisions_table = prefixed_table_name("spec_revisions")

    op.drop_index(f"ix_{revisions_table}_spec_id", table_name=revisions_table)
    op.drop_index(f"ix_{revisions_table}_project_id", table_name=revisions_table)
    op.drop_table(revisions_table)

    op.drop_index(f"ix_{approvals_table}_spec_id", table_name=approvals_table)
    op.drop_index(f"ix_{approvals_table}_project_id", table_name=approvals_table)
    op.drop_table(approvals_table)

    with op.batch_alter_table(ledger_table) as batch_op:
        batch_op.drop_column("constitution_hash")
        batch_op.drop_column("lease_expires_at")
        batch_op.drop_column("claimed_by")
        batch_op.drop_column("rev")
        batch_op.drop_column("depends_on_json")
