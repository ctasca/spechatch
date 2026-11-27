from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import inspect

from spechatch.incubator.database import (
    clear_engine_cache,
    downgrade_migrations,
    get_db_engine,
    run_migrations,
)
from spechatch.settings import get_settings


def test_alembic_upgrade_and_downgrade_default_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_url = f"sqlite:///{tmp_path / 'test_default.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    get_settings.cache_clear()
    clear_engine_cache()

    run_migrations("head", database_url=db_url)
    engine = get_db_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert {
        "spechatch_users",
        "spechatch_api_keys",
        "spechatch_projects",
        "spechatch_project_memberships",
        "spechatch_auth_audit_events",
        "spechatch_alembic_version",
    }.issubset(tables)

    downgrade_migrations("base", database_url=db_url)
    tables_after = set(inspect(engine).get_table_names())
    assert "spechatch_users" not in tables_after
    assert "spechatch_projects" not in tables_after

    clear_engine_cache()
    get_settings.cache_clear()


def test_alembic_upgrade_custom_prefix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_url = f"sqlite:///{tmp_path / 'test_custom.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "acme_")
    get_settings.cache_clear()
    clear_engine_cache()

    run_migrations("head", database_url=db_url)
    engine = get_db_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert {
        "acme_users",
        "acme_api_keys",
        "acme_projects",
        "acme_project_memberships",
        "acme_auth_audit_events",
        "acme_alembic_version",
    }.issubset(tables)

    clear_engine_cache()
    get_settings.cache_clear()
