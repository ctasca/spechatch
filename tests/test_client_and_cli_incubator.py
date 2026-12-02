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
from spechatch.settings import get_settings


class _FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def _bridge_urlopen_to_testclient(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Route stdlib urllib.request.urlopen calls directly into FastAPI TestClient."""

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
        url = req.full_url
        path = "/" + url.split("://", 1)[1].split("/", 1)[1]
        method = req.get_method()
        headers = dict(req.header_items())
        content = req.data if isinstance(req.data, bytes) else None
        resp = client.request(method, path, headers=headers, content=content)
        if resp.status_code >= 400:
            raise urllib.error.HTTPError(
                url,
                resp.status_code,
                resp.reason_phrase,
                hdrs=None,  # type: ignore[arg-type]
                fp=io.BytesIO(resp.content),
            )
        return _FakeHTTPResponse(resp.content, status=resp.status_code)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)


def test_cli_bootstrap_and_new_remote_with_project_secret_prefix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'cli_inc.db'}"
    admin_key = "shk_cli_bridge_admin_key_9999"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "adminpassword123")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", admin_key)
    get_settings.cache_clear()
    clear_engine_cache()

    repo = tmp_path / "demo-repo"
    repo.mkdir()
    global_env = tmp_path / "global.env"

    with TestClient(create_app(run_startup=True)) as client:
        # Provision project "demo" on incubator
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                headers={"Authorization": f"Bearer {admin_key}"},
                json={"slug": "demo", "name": "Demo Project"},
            ).status_code
            == 201
        )
        _bridge_urlopen_to_testclient(client, monkeypatch)

        # Initialize repo + store project-prefixed secret via `spechatch secret put`
        assert run_cli(["init", "--project", "demo"], cwd=repo, global_env=global_env) == 0
        assert (
            run_cli(["secret", "put", "API_KEY", admin_key], cwd=repo, global_env=global_env) == 0
        )
        assert run_cli(["new", "spec", "Local Existing Spec"], cwd=repo, global_env=global_env) == 0
        capsys.readouterr()

        # Bootstrap seeds counter past 000001 and syncs existing spec
        assert run_cli(["bootstrap"], cwd=repo, global_env=global_env) == 0
        boot_out = capsys.readouterr().out
        assert "Bootstrapped project 'demo'" in boot_out
        assert "1 spec(s) synced" in boot_out

        # `spechatch new --remote` allocates 000002 from incubator and upserts roadmap
        assert (
            run_cli(["new", "spec", "Remote Spec", "--remote"], cwd=repo, global_env=global_env)
            == 0
        )
        new_out = capsys.readouterr().out
        assert "Created spec 000002" in new_out

        # Verify incubator ledger now holds both 000001 and 000002
        rm_resp = client.get(
            "/api/spechatch/v1/projects/demo/roadmap",
            headers={"Authorization": f"Bearer {admin_key}"},
        )
        assert [row["spec_id"] for row in rm_resp.json()] == ["000001", "000002"]

    clear_engine_cache()
    get_settings.cache_clear()


def test_cli_new_remote_unreachable_prints_helpful_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def _fail_urlopen(*_args: Any, **_kwargs: Any) -> Any:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", _fail_urlopen)

    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    capsys.readouterr()

    exit_code = run_cli(["new", "spec", "Offline Test", "--remote"], cwd=tmp_path)
    err = capsys.readouterr().err
    assert exit_code == 1
    assert "--offline" in err


def test_cli_roadmap_sync_remote_and_dry_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'rm_remote.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://incubator.test")
    get_settings.cache_clear()
    clear_engine_cache()

    with TestClient(create_app(run_startup=True)) as client:
        _bridge_urlopen_to_testclient(client, monkeypatch)
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "demo", "name": "Demo"},
            ).status_code
            == 201
        )

        repo = tmp_path / "demo"
        repo.mkdir()
        assert run_cli(["init", "--project", "demo"], cwd=repo) == 0
        assert run_cli(["new", "spec", "Alpha"], cwd=repo) == 0
        assert run_cli(["new", "bugfix", "Beta"], cwd=repo) == 0
        capsys.readouterr()

        # --dry-run previews without pushing to DB
        assert run_cli(["roadmap", "sync", "--remote", "--dry-run"], cwd=repo) == 0
        dry_out = capsys.readouterr().out
        assert "[dry-run] Would upsert 2 spec(s)" in dry_out
        assert client.get("/api/spechatch/v1/projects/demo/roadmap").json() == []

        # Live --remote writes local ROADMAP.md AND upserts both specs to incubator DB
        assert run_cli(["roadmap", "sync", "--remote"], cwd=repo) == 0
        out = capsys.readouterr().out
        assert "Synced 2 spec(s) to incubator project 'demo'." in out
        assert (repo / "specs" / "ROADMAP.md").is_file()
        rows = client.get("/api/spechatch/v1/projects/demo/roadmap").json()
        assert {r["spec_id"] for r in rows} == {"000001", "BUG-0001"}

    clear_engine_cache()
    get_settings.cache_clear()
