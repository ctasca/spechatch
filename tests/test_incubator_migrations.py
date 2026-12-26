from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import inspect

from spechatch.incubator.database import (
    clear_engine_cache,
    downgrade_migrations,
    get_db_engine,
    normalize_database_url,
    run_migrations,
)
from spechatch.settings import get_settings


def test_normalize_database_url_for_neon() -> None:
    assert (
        normalize_database_url("postgresql://user:pass@ep-cool.neon.tech/neondb?sslmode=require")
        == "postgresql+psycopg://user:pass@ep-cool.neon.tech/neondb?sslmode=require"
    )
    assert (
        normalize_database_url("postgres://user:pass@ep-cool.neon.tech/neondb")
        == "postgresql+psycopg://user:pass@ep-cool.neon.tech/neondb"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert normalize_database_url("sqlite:///local.db") == "sqlite:///local.db"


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
        "spechatch_spec_counters",
        "spechatch_idempotency_records",
        "spechatch_spec_ledger",
        "spechatch_spec_test_runs",
        "spechatch_spec_approvals",
        "spechatch_spec_revisions",
        "spechatch_project_webhooks",
        "spechatch_webhook_deliveries",
        "spechatch_project_settings",
        "spechatch_alembic_version",
    }.issubset(tables)

    wh_cols = {c["name"] for c in inspect(engine).get_columns("spechatch_project_webhooks")}
    assert "payload_format" in wh_cols
    assert "payload_template" in wh_cols

    ledger_cols = {c["name"] for c in inspect(engine).get_columns("spechatch_spec_ledger")}
    assert {
        "depends_on_json",
        "rev",
        "claimed_by",
        "lease_expires_at",
        "constitution_hash",
        "health",
        "last_regression_commit",
        "last_regression_branch",
        "last_regression_test",
        "closed_reason",
    }.issubset(ledger_cols)

    # 0011_spec_closed_reason downgrade removes closed_reason cleanly
    downgrade_migrations("0010_decisions_ledger", database_url=db_url)
    ledger_cols_010 = {c["name"] for c in inspect(engine).get_columns("spechatch_spec_ledger")}
    assert "closed_reason" not in ledger_cols_010
    run_migrations("head", database_url=db_url)
    ledger_cols_011 = {c["name"] for c in inspect(engine).get_columns("spechatch_spec_ledger")}
    assert "closed_reason" in ledger_cols_011

    proj_cols_008 = {c["name"] for c in inspect(engine).get_columns("spechatch_projects")}
    assert {"current_version", "version_updated_at"}.issubset(proj_cols_008)

    downgrade_migrations("0007_webhook_templates", database_url=db_url)
    proj_cols_007 = {c["name"] for c in inspect(engine).get_columns("spechatch_projects")}
    assert "current_version" not in proj_cols_007
    assert "version_updated_at" not in proj_cols_007

    downgrade_migrations("0006_webhook_deliveries", database_url=db_url)
    wh_cols_006 = {c["name"] for c in inspect(engine).get_columns("spechatch_project_webhooks")}
    assert "payload_template" not in wh_cols_006
    assert "payload_format" in wh_cols_006

    downgrade_migrations("0005_project_settings", database_url=db_url)
    tables_005 = set(inspect(engine).get_table_names())
    assert "spechatch_webhook_deliveries" not in tables_005
    wh_cols_005 = {c["name"] for c in inspect(engine).get_columns("spechatch_project_webhooks")}
    assert "payload_format" not in wh_cols_005

    downgrade_migrations("0004_health_and_webhooks", database_url=db_url)
    tables_004 = set(inspect(engine).get_table_names())
    assert "spechatch_project_settings" not in tables_004
    assert "spechatch_project_webhooks" in tables_004

    downgrade_migrations("0003_coordination_and_events", database_url=db_url)
    tables_003 = set(inspect(engine).get_table_names())
    assert "spechatch_project_webhooks" not in tables_003
    assert "spechatch_spec_approvals" in tables_003

    downgrade_migrations("0002_ledger_and_counters", database_url=db_url)
    tables_mid = set(inspect(engine).get_table_names())
    assert "spechatch_spec_approvals" not in tables_mid
    assert "spechatch_spec_revisions" not in tables_mid
    assert "spechatch_spec_ledger" in tables_mid

    downgrade_migrations("base", database_url=db_url)
    tables_after = set(inspect(engine).get_table_names())
    assert "spechatch_users" not in tables_after
    assert "spechatch_spec_counters" not in tables_after
    assert "spechatch_spec_ledger" not in tables_after

    clear_engine_cache()
    get_settings.cache_clear()


def test_alembic_revision_ids_fit_postgres_varchar32() -> None:
    from alembic.script import ScriptDirectory

    from spechatch.incubator.database import get_alembic_config

    script = ScriptDirectory.from_config(get_alembic_config())
    for rev in script.walk_revisions():
        assert len(rev.revision) <= 32, (
            f"Alembic revision ID '{rev.revision}' exceeds PostgreSQL VARCHAR(32) limit "
            f"({len(rev.revision)} chars)."
        )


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
        "acme_webhook_deliveries",
        "acme_alembic_version",
    }.issubset(tables)

    clear_engine_cache()
    get_settings.cache_clear()


def test_alembic_migrations_are_bundled_inside_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from alembic import command

    from spechatch.incubator.database import get_alembic_config

    db_url = f"sqlite:///{tmp_path / 'wheel_sim.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    get_settings.cache_clear()
    clear_engine_cache()

    # Simulate an installed PyPI wheel where repo-level alembic.ini does not exist
    cfg = get_alembic_config(db_url, use_ini=False)
    script_loc = Path(cfg.get_main_option("script_location") or "")
    assert script_loc.is_dir()
    assert (script_loc / "env.py").is_file()
    assert script_loc.parts[-3:] == ("spechatch", "incubator", "migrations")

    command.upgrade(cfg, "head")
    engine = get_db_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert {"spechatch_users", "spechatch_spec_ledger", "spechatch_webhook_deliveries"}.issubset(
        tables
    )
    ledger_cols = {c["name"] for c in inspect(engine).get_columns("spechatch_spec_ledger")}
    assert "estimate" in ledger_cols

    clear_engine_cache()
    get_settings.cache_clear()
