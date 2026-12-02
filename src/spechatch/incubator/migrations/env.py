"""Alembic migration environment configured for SQLModel and SPECHATCH_TABLE_PREFIX."""

from __future__ import annotations

from typing import Any

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlmodel import SQLModel

from spechatch.incubator.database import normalize_database_url
from spechatch.incubator.models import apply_model_table_prefix
from spechatch.settings import get_settings

config = context.config


def _resolve_url_and_prefix() -> tuple[str, str]:
    settings = get_settings()
    prefix = apply_model_table_prefix(settings.table_prefix)
    configured_url = config.get_main_option("sqlalchemy.url")
    url = normalize_database_url(configured_url or settings.effective_database_url)
    return url, prefix


def _include_object(
    obj: Any,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: Any,
) -> bool:
    _, prefix = _resolve_url_and_prefix()
    if type_ == "table" and name is not None and prefix:
        return name.startswith(prefix)
    return True


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url, prefix = _resolve_url_and_prefix()
    context.configure(
        url=url,
        target_metadata=SQLModel.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table=f"{prefix}alembic_version",
        include_object=_include_object,
        render_as_batch=url.startswith("sqlite"),
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    url, prefix = _resolve_url_and_prefix()
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = url

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=SQLModel.metadata,
            version_table=f"{prefix}alembic_version",
            include_object=_include_object,
            render_as_batch=(connection.dialect.name == "sqlite"),
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
