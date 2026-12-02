"""Add spec_counters, idempotency_records, spec_ledger, and spec_test_runs tables.

Revision ID: 0002_ledger_and_counters
Revises: 0001_auth_and_projects
Create Date: 2026-11-27 16:18:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0002_ledger_and_counters"
down_revision: str | None = "0001_auth_and_projects"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    counters_table = prefixed_table_name("spec_counters")
    idem_table = prefixed_table_name("idempotency_records")
    ledger_table = prefixed_table_name("spec_ledger")
    runs_table = prefixed_table_name("spec_test_runs")

    # 1. spec_counters
    op.create_table(
        counters_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("counter_name", sa.String(length=64), nullable=False),
        sa.Column("prefix", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("next_value", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("pad", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id", "counter_name", name=f"uq_{counters_table}_project_counter"
        ),
    )
    op.create_index(f"ix_{counters_table}_project_id", counters_table, ["project_id"], unique=False)

    # 2. idempotency_records
    op.create_table(
        idem_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=256), nullable=False),
        sa.Column("counter_name", sa.String(length=64), nullable=False),
        sa.Column("allocated_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "idempotency_key", name=f"uq_{idem_table}_project_key"),
    )
    op.create_index(f"ix_{idem_table}_project_id", idem_table, ["project_id"], unique=False)

    # 3. spec_ledger
    op.create_table(
        ledger_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("spec_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("epic_id", sa.String(length=64), nullable=True),
        sa.Column("version", sa.String(length=64), nullable=True),
        sa.Column("owner", sa.String(length=128), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("tasks_done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tasks_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("test_status", sa.String(length=32), nullable=False, server_default="none"),
        sa.Column("test_content_hash", sa.String(length=64), nullable=True),
        sa.Column("abandoned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "spec_id", name=f"uq_{ledger_table}_project_spec"),
    )
    op.create_index(f"ix_{ledger_table}_project_id", ledger_table, ["project_id"], unique=False)
    op.create_index(f"ix_{ledger_table}_kind", ledger_table, ["kind"], unique=False)
    op.create_index(f"ix_{ledger_table}_status", ledger_table, ["status"], unique=False)
    op.create_index(f"ix_{ledger_table}_epic_id", ledger_table, ["epic_id"], unique=False)

    # 4. spec_test_runs
    op.create_table(
        runs_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("spec_id", sa.String(length=64), nullable=False),
        sa.Column("result", sa.String(length=32), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("commit_sha", sa.String(length=64), nullable=True),
        sa.Column("executed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(f"ix_{runs_table}_project_id", runs_table, ["project_id"], unique=False)
    op.create_index(f"ix_{runs_table}_spec_id", runs_table, ["spec_id"], unique=False)


def downgrade() -> None:
    counters_table = prefixed_table_name("spec_counters")
    idem_table = prefixed_table_name("idempotency_records")
    ledger_table = prefixed_table_name("spec_ledger")
    runs_table = prefixed_table_name("spec_test_runs")

    op.drop_index(f"ix_{runs_table}_spec_id", table_name=runs_table)
    op.drop_index(f"ix_{runs_table}_project_id", table_name=runs_table)
    op.drop_table(runs_table)

    op.drop_index(f"ix_{ledger_table}_epic_id", table_name=ledger_table)
    op.drop_index(f"ix_{ledger_table}_status", table_name=ledger_table)
    op.drop_index(f"ix_{ledger_table}_kind", table_name=ledger_table)
    op.drop_index(f"ix_{ledger_table}_project_id", table_name=ledger_table)
    op.drop_table(ledger_table)

    op.drop_index(f"ix_{idem_table}_project_id", table_name=idem_table)
    op.drop_table(idem_table)

    op.drop_index(f"ix_{counters_table}_project_id", table_name=counters_table)
    op.drop_table(counters_table)
