"""Tests for MySQL/MariaDB URL normalization, SQLModel DDL compilation, and Alembic migrations."""

from __future__ import annotations

import builtins
import io
import re
from contextlib import redirect_stdout
from typing import Any

import pytest
from alembic import command
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable
from sqlmodel import SQLModel

from spechatch.incubator.database import (
    clear_engine_cache,
    get_alembic_config,
    get_db_engine,
    normalize_database_url,
)
from spechatch.incubator.models import apply_model_table_prefix


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "mysql://user:pass@db.example.com:3306/spechatch?charset=utf8mb4",
            "mysql+pymysql://user:pass@db.example.com:3306/spechatch?charset=utf8mb4",
        ),
        (
            "mariadb://user:pass@db.example.com:3306/spechatch",
            "mysql+pymysql://user:pass@db.example.com:3306/spechatch",
        ),
        (
            "mysql+pymysql://user:pass@localhost:3306/spechatch",
            "mysql+pymysql://user:pass@localhost:3306/spechatch",
        ),
        (
            "mysql+mysqldb://user:pass@localhost:3306/spechatch",
            "mysql+mysqldb://user:pass@localhost:3306/spechatch",
        ),
        (
            "postgres://user:pass@ep-demo.neon.tech/neondb?sslmode=require",
            "postgresql+psycopg://user:pass@ep-demo.neon.tech/neondb?sslmode=require",
        ),
        ("sqlite:///spechatch.db", "sqlite:///spechatch.db"),
    ],
)
def test_normalize_database_url_supports_mysql_and_mariadb(raw: str, expected: str) -> None:
    assert normalize_database_url(raw) == expected


def test_all_sqlmodel_tables_compile_cleanly_for_mysql_dialect() -> None:
    apply_model_table_prefix("spechatch_")
    dialect = mysql.dialect()
    tables = list(SQLModel.metadata.sorted_tables)
    assert len(tables) >= 10

    for table in tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert f"CREATE TABLE {table.name}" in ddl


def test_alembic_migrations_0001_to_0005_compile_clean_mysql_ddl() -> None:
    mysql_url = "mysql://user:pass@localhost:3306/spechatch?charset=utf8mb4"
    cfg = get_alembic_config(database_url=mysql_url)
    buf = io.StringIO()
    with redirect_stdout(buf):
        command.upgrade(cfg, "head", sql=True)

    sql_text = buf.getvalue()
    assert "CREATE TABLE spechatch_users" in sql_text
    assert "CREATE TABLE spechatch_spec_ledger" in sql_text
    assert "CREATE TABLE spechatch_spec_revisions" in sql_text
    assert "CREATE TABLE spechatch_project_webhooks" in sql_text
    assert "CREATE TABLE spechatch_project_settings" in sql_text

    # No SQLite batch-mode temporary tables on MySQL
    assert "_alembic_tmp_" not in sql_text

    # MySQL rejects literal DEFAULT clauses on TEXT columns (Error 1101)
    assert re.search(r"\bTEXT\b[^\n,;]*\bDEFAULT\b", sql_text, re.IGNORECASE) is None


def test_get_db_engine_raises_actionable_error_when_pymysql_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_engine_cache()
    real_import = builtins.__import__

    def _block_pymysql(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "pymysql" or name.startswith("pymysql."):
            raise ImportError("No module named 'pymysql'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _block_pymysql)
    with pytest.raises(ImportError, match="spechatch\\[incubator,mysql\\]"):
        get_db_engine("mysql://user:pass@localhost:3306/spechatch")
    clear_engine_cache()
