"""Database engine, Neon PostgreSQL URL normalization, session dependency, and Alembic runner."""

from __future__ import annotations

import re
import sqlite3
import threading
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, event, text
from sqlalchemy.engine import make_url
from sqlmodel import Session, create_engine

from spechatch.incubator.models import apply_model_table_prefix
from spechatch.settings import get_settings

_ENGINES: dict[str, Engine] = {}
_ENGINE_LOCK = threading.Lock()


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL/Neon and MySQL/MariaDB URLs to supported SQLAlchemy drivers."""
    stripped = url.strip()
    if stripped.startswith("postgres://"):
        return "postgresql+psycopg://" + stripped[len("postgres://") :]
    if stripped.startswith("postgresql://"):
        return "postgresql+psycopg://" + stripped[len("postgresql://") :]
    if stripped.startswith("mysql://"):
        return "mysql+pymysql://" + stripped[len("mysql://") :]
    if stripped.startswith("mariadb://"):
        return "mysql+pymysql://" + stripped[len("mariadb://") :]
    return stripped


def get_db_engine(database_url: str | None = None) -> Engine:
    """Return a cached SQLAlchemy/SQLModel engine for the configured database URL.

    Schema creation and migrations are handled exclusively by Alembic (never `create_all`).
    """
    apply_model_table_prefix()
    raw_url = database_url or get_settings().effective_database_url
    url = normalize_database_url(raw_url)
    if url.startswith("mysql+pymysql://"):
        try:
            import pymysql  # type: ignore[import-untyped]  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "MySQL/MariaDB driver 'pymysql' is not installed. "
                "Install it with 'uv sync --extra incubator --extra mysql' "
                "or 'pip install \"spechatch[incubator,mysql]\"'."
            ) from exc
    with _ENGINE_LOCK:
        if url not in _ENGINES:
            connect_args: dict[str, Any] = {}
            engine_kwargs: dict[str, Any] = {}
            if url.startswith("sqlite"):
                connect_args["check_same_thread"] = False
                connect_args["timeout"] = 30
            else:
                # Serverless Neon PostgreSQL resilience (idle compute suspend recovery)
                engine_kwargs["pool_pre_ping"] = True
                engine_kwargs["pool_recycle"] = 300

            engine = create_engine(url, connect_args=connect_args, **engine_kwargs)
            if url.startswith("sqlite"):

                @event.listens_for(engine, "connect")
                def _sqlite_wal(dbapi_conn: Any, _record: Any) -> None:
                    cursor = dbapi_conn.cursor()
                    cursor.execute("PRAGMA journal_mode=WAL")
                    cursor.execute("PRAGMA busy_timeout=30000")
                    cursor.close()

            _ENGINES[url] = engine
        return _ENGINES[url]


def clear_engine_cache() -> None:
    """Dispose and clear cached database engines (used in test teardown)."""
    with _ENGINE_LOCK:
        for eng in _ENGINES.values():
            eng.dispose()
        _ENGINES.clear()


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a SQLModel database session."""
    engine = get_db_engine()
    with Session(engine) as session:
        yield session


def get_alembic_config(
    database_url: str | None = None,
    *,
    use_ini: bool = True,
) -> Config:
    """Construct an Alembic Config pointing at the bundled `incubator/migrations/` directory.

    Works identically in editable repo checkouts and installed PyPI wheels where `alembic.ini`
    is not present on disk.
    """
    pkg_migrations = Path(__file__).resolve().parent / "migrations"
    repo_root = Path(__file__).resolve().parents[3]
    ini_path = repo_root / "alembic.ini"
    cfg = Config(str(ini_path) if (use_ini and ini_path.is_file()) else None)
    cfg.set_main_option("script_location", str(pkg_migrations))
    cfg.set_main_option("path_separator", "os")
    cfg.set_main_option("version_path_separator", "os")
    raw_url = database_url or get_settings().effective_database_url
    cfg.set_main_option("sqlalchemy.url", normalize_database_url(raw_url))
    return cfg


def run_migrations(revision: str = "head", database_url: str | None = None) -> None:
    """Apply Alembic migrations up to `revision` (default `'head'`)."""
    apply_model_table_prefix()
    cfg = get_alembic_config(database_url=database_url)
    command.upgrade(cfg, revision)


_CREDENTIAL_RE = re.compile(r"(://[^:/@\s]+:)([^@\s]+)(@)")


def _sanitize_db_error(message: str) -> str:
    """Redact credentials if a database URL appears in an exception message."""
    return _CREDENTIAL_RE.sub(r"\1***\3", message)


def ping_database(database_url: str | None = None) -> tuple[bool, float, str | None]:
    """Execute a live `SELECT 1` probe and return `(ok, latency_ms, sanitized_error)`.

    For SQLite URLs, probes directly in strict read-only URI mode (`mode=ro`) without
    executing `PRAGMA journal_mode=WAL` or creating a missing database file on disk.
    """
    start = time.perf_counter()
    try:
        raw_url = database_url or get_settings().effective_database_url
        url = normalize_database_url(raw_url)
        parsed = make_url(url)
        if parsed.drivername.startswith("sqlite"):
            db_target = parsed.database
            if db_target in (None, "", ":memory:"):
                raw_conn = sqlite3.connect(":memory:")
            else:
                ro_uri = f"{Path(db_target).resolve().as_uri()}?mode=ro"
                raw_conn = sqlite3.connect(ro_uri, uri=True)
            try:
                raw_conn.execute("SELECT 1").fetchone()
            finally:
                raw_conn.close()
        else:
            engine = get_db_engine(database_url)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return True, elapsed_ms, None
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return False, elapsed_ms, _sanitize_db_error(str(exc))


def downgrade_migrations(revision: str = "base", database_url: str | None = None) -> None:
    """Downgrade Alembic migrations to `revision` (used in migration tests)."""
    apply_model_table_prefix()
    cfg = get_alembic_config(database_url=database_url)
    command.downgrade(cfg, revision)
