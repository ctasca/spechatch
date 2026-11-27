"""Create users, api_keys, projects, project_memberships, and auth_audit_events tables.

Revision ID: 0001_auth_and_projects
Revises:
Create Date: 2026-11-27 15:38:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from spechatch.settings import prefixed_table_name

revision: str = "0001_auth_and_projects"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    users_table = prefixed_table_name("users")
    api_keys_table = prefixed_table_name("api_keys")
    projects_table = prefixed_table_name("projects")
    memberships_table = prefixed_table_name("project_memberships")
    events_table = prefixed_table_name("auth_audit_events")

    # 1. users
    op.create_table(
        users_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("full_name", sa.String(length=256), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(f"ix_{users_table}_username", users_table, ["username"], unique=True)
    op.create_index(f"ix_{users_table}_role", users_table, ["role"], unique=False)
    op.create_index(f"ix_{users_table}_created_at", users_table, ["created_at"], unique=False)

    # 2. api_keys
    op.create_table(
        api_keys_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("key_prefix", sa.String(length=32), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("actor_type", sa.String(length=16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(f"ix_{api_keys_table}_user_id", api_keys_table, ["user_id"], unique=False)
    op.create_index(f"ix_{api_keys_table}_key_hash", api_keys_table, ["key_hash"], unique=True)

    # 3. projects
    op.create_table(
        projects_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("slug", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(f"ix_{projects_table}_slug", projects_table, ["slug"], unique=True)
    op.create_index(f"ix_{projects_table}_created_at", projects_table, ["created_at"], unique=False)

    # 4. project_memberships
    op.create_table(
        memberships_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "user_id", name=f"uq_{memberships_table}_project_user"),
    )
    op.create_index(
        f"ix_{memberships_table}_project_id", memberships_table, ["project_id"], unique=False
    )
    op.create_index(f"ix_{memberships_table}_user_id", memberships_table, ["user_id"], unique=False)

    # 5. auth_audit_events
    op.create_table(
        events_table,
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("actor_role", sa.String(length=32), nullable=False),
        sa.Column("auth_method", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("resource", sa.String(length=128), nullable=False),
        sa.Column("client_ip", sa.String(length=45), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(f"ix_{events_table}_created_at", events_table, ["created_at"], unique=False)
    op.create_index(f"ix_{events_table}_actor_id", events_table, ["actor_id"], unique=False)
    op.create_index(f"ix_{events_table}_action", events_table, ["action"], unique=False)


def downgrade() -> None:
    users_table = prefixed_table_name("users")
    api_keys_table = prefixed_table_name("api_keys")
    projects_table = prefixed_table_name("projects")
    memberships_table = prefixed_table_name("project_memberships")
    events_table = prefixed_table_name("auth_audit_events")

    op.drop_index(f"ix_{events_table}_action", table_name=events_table)
    op.drop_index(f"ix_{events_table}_actor_id", table_name=events_table)
    op.drop_index(f"ix_{events_table}_created_at", table_name=events_table)
    op.drop_table(events_table)

    op.drop_index(f"ix_{memberships_table}_user_id", table_name=memberships_table)
    op.drop_index(f"ix_{memberships_table}_project_id", table_name=memberships_table)
    op.drop_table(memberships_table)

    op.drop_index(f"ix_{projects_table}_created_at", table_name=projects_table)
    op.drop_index(f"ix_{projects_table}_slug", table_name=projects_table)
    op.drop_table(projects_table)

    op.drop_index(f"ix_{api_keys_table}_key_hash", table_name=api_keys_table)
    op.drop_index(f"ix_{api_keys_table}_user_id", table_name=api_keys_table)
    op.drop_table(api_keys_table)

    op.drop_index(f"ix_{users_table}_created_at", table_name=users_table)
    op.drop_index(f"ix_{users_table}_role", table_name=users_table)
    op.drop_index(f"ix_{users_table}_username", table_name=users_table)
    op.drop_table(users_table)
