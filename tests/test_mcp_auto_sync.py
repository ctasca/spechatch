"""Tests for `SPECHATCH_INCUBATOR_AUTO_SYNC` setting and MCP auto-sync behavior."""

from __future__ import annotations

import io
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.settings import get_settings, load_settings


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


def test_settings_loads_incubator_auto_sync(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SPECHATCH_INCUBATOR_AUTO_SYNC", raising=False)
    monkeypatch.delenv("SPECHATCH_DEMO_INCUBATOR_AUTO_SYNC", raising=False)
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0

    empty_env = tmp_path / "empty.env"
    assert load_settings(cwd=tmp_path, global_env=empty_env).incubator_auto_sync is False

    local_env = tmp_path / ".spechatch" / ".env"
    local_env.parent.mkdir(parents=True, exist_ok=True)
    local_env.write_text("SPECHATCH_INCUBATOR_AUTO_SYNC=true\n", encoding="utf-8")
    assert load_settings(cwd=tmp_path, global_env=empty_env).incubator_auto_sync is True

    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "false")
    assert load_settings(cwd=tmp_path, global_env=empty_env).incubator_auto_sync is False


def test_mcp_auto_sync_enabled_syncs_and_respects_local_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "autosync.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "true")
    clear_engine_cache()
    get_settings.cache_clear()

    repo = tmp_path / "repo"
    repo.mkdir()
    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "autosync"], cwd=repo, global_env=empty_env) == 0
    assert run_cli(["constitute"], cwd=repo, global_env=empty_env) == 0

    app = create_app()
    with TestClient(app) as client:
        _bridge_urlopen(monkeypatch, client)
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "autosync", "name": "AutoSync"},
            ).status_code
            == 201
        )

        toolset = SpechatchMCPToolset(repo, global_env=empty_env)

        # 1. new_spec without `remote` auto-syncs to Incubator
        created = toolset.new_spec(kind="spec", title="Auto Synced Spec")
        assert created["id"] == "000001"
        assert created["auto_synced"] is True

        rm_rows = client.get("/api/spechatch/v1/projects/autosync/roadmap").json()
        assert len(rm_rows) == 1
        assert rm_rows[0]["spec_id"] == "000001"

        # 2. step without `remote` auto-syncs
        step_res = toolset.step(spec_id="000001")
        assert step_res["synced_remote"] is True

        # 3. roadmap_sync without `remote` auto-syncs
        rm_res = toolset.roadmap_sync()
        assert rm_res["upserted"] == 1
        assert rm_res["auto_synced"] is True

        # 4. context without `remote` includes remote payload
        ctx_res = toolset.context(spec_id="000001")
        assert ctx_res["auto_synced"] is True
        assert ctx_res["remote"]["project_slug"] == "autosync"

        # 5. Explicit remote=False bypasses Incubator
        local_spec = toolset.new_spec(kind="bugfix", title="Local Only Bug", remote=False)
        assert local_spec["id"] == "BUG-0001"
        assert "auto_synced" not in local_spec
        rm_rows_after = client.get("/api/spechatch/v1/projects/autosync/roadmap").json()
        assert len(rm_rows_after) == 1

        # 6. offline=True stays offline DRAFT-*
        draft_spec = toolset.new_spec(kind="spec", title="Offline Draft", offline=True)
        assert draft_spec["id"].startswith("DRAFT-")

    clear_engine_cache()
    get_settings.cache_clear()


def test_mcp_auto_sync_graceful_fallback_when_incubator_unreachable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "true")

    def _fail_urlopen(_req: urllib.request.Request, timeout: float = 15.0) -> Any:
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", _fail_urlopen)

    empty_env = tmp_path / "empty.env"
    assert (
        run_cli(["init", "--project", "offlinefallback"], cwd=tmp_path, global_env=empty_env) == 0
    )
    toolset = SpechatchMCPToolset(tmp_path, global_env=empty_env)

    # Implicit auto-sync succeeds locally with a warning
    res_auto = toolset.new_spec(kind="spec", title="Graceful Local Spec")
    assert res_auto["id"] == "000001"
    assert res_auto["auto_synced"] is False
    assert "Auto-sync skipped" in res_auto["warning"]

    rm_auto = toolset.roadmap_sync()
    assert rm_auto["changed"] is True
    assert rm_auto["auto_synced"] is False
    assert "Auto-sync skipped" in rm_auto["warning"]

    step_auto = toolset.step(spec_id="000001")
    assert step_auto["synced_remote"] is False
    assert "Auto-sync skipped" in step_auto["warning"]

    # Explicit remote=True still fails fast with an error
    res_strict = toolset.new_spec(kind="spec", title="Strict Remote Spec", remote=True)
    assert "error" in res_strict


def test_man_raw_documents_incubator_auto_sync(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(["man", "--raw"]) == 0
    assert "SPECHATCH_INCUBATOR_AUTO_SYNC" in capsys.readouterr().out
