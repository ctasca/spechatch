"""Tests for live DB-probing /health endpoint, `spechatch healthcheck`/`ping` CLI, and MCP tool."""

from __future__ import annotations

import builtins
import io
import json
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.incubator.app import create_app
from spechatch.incubator.database import _sanitize_db_error, clear_engine_cache, ping_database
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.settings import get_settings


def _bridge_urlopen(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    class _FakeResp:
        def __init__(self, body: bytes, status: int) -> None:
            self._body = body
            self.status = status

        def read(self) -> bytes:
            return self._body

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 15.0) -> _FakeResp:
        url = req.full_url
        path = url.split("http://127.0.0.1:8787", 1)[-1]
        resp = client.request(
            req.get_method(),
            path,
            headers=dict(req.header_items()),
            content=req.data,
        )
        if resp.status_code >= 400:
            raise urllib.error.HTTPError(
                url,
                resp.status_code,
                resp.reason_phrase,
                hdrs=resp.headers,  # type: ignore[arg-type]
                fp=io.BytesIO(resp.content),
            )
        return _FakeResp(resp.content, resp.status_code)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)


def test_health_endpoint_ok_and_degraded_503(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "hc.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    clear_engine_cache()
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        r_ok = client.get("/api/spechatch/v1/health")
        assert r_ok.status_code == 200
        body = r_ok.json()
        assert body["status"] == "ok"
        assert body["db_status"] == "ok"
        assert body["db_latency_ms"] >= 0.0
        assert body["version"]

        # Simulate DB failure -> 503 degraded
        monkeypatch.setattr(
            "spechatch.incubator.routes_auth.ping_database",
            lambda _url: (False, 12.5, "connection refused"),
        )
        r_bad = client.get("/api/spechatch/v1/health")
        assert r_bad.status_code == 503
        bad_body = r_bad.json()
        assert bad_body["status"] == "degraded"
        assert bad_body["db_status"] == "error"
        assert bad_body["db_error"] == "connection refused"

    clear_engine_cache()
    get_settings.cache_clear()


def test_cli_healthcheck_and_ping_http_modes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_file = tmp_path / "hc_cli.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    clear_engine_cache()
    get_settings.cache_clear()

    empty_env = tmp_path / "empty.env"
    app = create_app()
    with TestClient(app) as client:
        _bridge_urlopen(monkeypatch, client)

        # Works even outside a project directory (no spechatch.project.yml)
        rc = run_cli(["healthcheck"], cwd=tmp_path, global_env=empty_env)
        assert rc == 0
        out = capsys.readouterr().out
        assert "[OK] Incubator" in out
        assert "db=ok" in out

        # `ping --json` returns structured JSON
        rc_ping = run_cli(["ping", "--json"], cwd=tmp_path, global_env=empty_env)
        assert rc_ping == 0
        data = json.loads(capsys.readouterr().out)
        assert data["ok"] is True
        assert data["mode"] == "http"
        assert data["db_status"] == "ok"
        assert data["http_latency_ms"] >= 0.0

        # Degraded 503 -> exit 1
        monkeypatch.setattr(
            "spechatch.incubator.routes_auth.ping_database",
            lambda _url: (False, 4.2, "neon sleeping"),
        )
        rc_deg = run_cli(["healthcheck", "--json"], cwd=tmp_path, global_env=empty_env)
        assert rc_deg == 1
        deg = json.loads(capsys.readouterr().out)
        assert deg["ok"] is False
        assert deg["status"] == "degraded"
        assert deg["db_error"] == "neon sleeping"

    # Unreachable server -> exit 1
    def _fail_urlopen(_req: urllib.request.Request, timeout: float = 15.0) -> Any:
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", _fail_urlopen)
    rc_unreach = run_cli(["ping"], cwd=tmp_path, global_env=empty_env)
    assert rc_unreach == 1
    assert "[UNREACHABLE]" in capsys.readouterr().err

    clear_engine_cache()
    get_settings.cache_clear()


def test_cli_healthcheck_direct_db_and_missing_extra(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_file = tmp_path / "direct.db"
    sqlite3.connect(db_file).close()
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    clear_engine_cache()
    get_settings.cache_clear()

    empty_env = tmp_path / "empty.env"
    rc = run_cli(["ping", "--db", "--json"], cwd=tmp_path, global_env=empty_env)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["mode"] == "db"
    assert payload["db_status"] == "ok"
    assert payload["db_latency_ms"] >= 0.0

    # Simulate missing [incubator] extra
    real_import = builtins.__import__

    def _block_db(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "spechatch.incubator.database":
            raise ImportError("No module named 'sqlmodel'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _block_db)
    rc_missing = run_cli(["healthcheck", "--db"], cwd=tmp_path, global_env=empty_env)
    assert rc_missing == 1
    assert "uv sync --extra incubator" in capsys.readouterr().err

    clear_engine_cache()
    get_settings.cache_clear()


def test_mcp_healthcheck_http_and_db_modes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "mcp_hc.db"
    sqlite3.connect(db_file).close()
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    clear_engine_cache()
    get_settings.cache_clear()

    toolset = SpechatchMCPToolset(tmp_path, global_env=tmp_path / "empty.env")

    # Direct DB mode
    db_res = toolset.healthcheck(db_only=True)
    assert db_res["ok"] is True
    assert db_res["mode"] == "db"

    # HTTP mode
    app = create_app()
    with TestClient(app) as client:
        _bridge_urlopen(monkeypatch, client)
        http_res = toolset.healthcheck()
        assert http_res["ok"] is True
        assert http_res["mode"] == "http"
        assert http_res["db_status"] == "ok"

    clear_engine_cache()
    get_settings.cache_clear()


def test_sanitize_db_error_redacts_password() -> None:
    raw = "failed connecting to postgresql+psycopg://admin:supersecret@ep-demo.neon.tech/neondb"
    sanitized = _sanitize_db_error(raw)
    assert "supersecret" not in sanitized
    assert "postgresql+psycopg://admin:***@ep-demo.neon.tech/neondb" in sanitized


def test_ping_database_sqlite_is_strictly_read_only(tmp_path: Path) -> None:
    """BUG-0012 (AC-1, AC-2, AC-3): SQLite ping preserves journal_mode, never creates missing files, and supports :memory:."""
    # AC-1: existing SQLite DB in DELETE journal mode stays DELETE (not mutated to WAL)
    db_file = tmp_path / "readonly_probe.db"
    init_conn = sqlite3.connect(db_file)
    try:
        init_conn.execute("PRAGMA journal_mode=DELETE").fetchone()
        init_conn.execute("CREATE TABLE probe_check (id INTEGER PRIMARY KEY)")
        init_conn.commit()
    finally:
        init_conn.close()

    ok, latency_ms, err = ping_database(f"sqlite:///{db_file}")
    assert ok is True
    assert latency_ms >= 0.0
    assert err is None

    verify_conn = sqlite3.connect(db_file)
    try:
        mode = verify_conn.execute("PRAGMA journal_mode").fetchone()
        assert mode is not None and str(mode[0]).lower() == "delete"
    finally:
        verify_conn.close()

    # AC-2: non-existent SQLite file returns error and is NOT created on disk
    missing_db = tmp_path / "does_not_exist.db"
    assert not missing_db.exists()
    ok_missing, _lat, err_missing = ping_database(f"sqlite:///{missing_db}")
    assert ok_missing is False
    assert err_missing is not None
    assert not missing_db.exists()

    # AC-3: in-memory SQLite URL succeeds cleanly
    ok_mem, lat_mem, err_mem = ping_database("sqlite:///:memory:")
    assert ok_mem is True
    assert lat_mem >= 0.0
    assert err_mem is None
