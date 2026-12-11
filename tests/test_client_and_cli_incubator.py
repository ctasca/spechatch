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


def test_incubator_client_catches_read_timeout_and_http_disconnect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """BUG-0011 (AC-1, AC-2): raw TimeoutError, RemoteDisconnected, and OSError map to IncubatorClientError."""
    import http.client

    from spechatch.client import IncubatorClient, IncubatorClientError

    client = IncubatorClient(base_url="http://127.0.0.1:8787", timeout=12.5)

    def _raise_timeout(*_args: object, **_kwargs: object) -> object:
        raise TimeoutError("timed out")

    monkeypatch.setattr("urllib.request.urlopen", _raise_timeout)
    with pytest.raises(IncubatorClientError) as exc_info:
        client.ingest_tests("demo", results=[])
    msg = str(exc_info.value)
    assert "timed out after 12.5s" in msg
    assert "SPECHATCH_TIMEOUT" in msg
    assert "--timeout" in msg

    def _raise_disconnect(*_args: object, **_kwargs: object) -> object:
        raise http.client.RemoteDisconnected("Remote end closed connection")

    monkeypatch.setattr("urllib.request.urlopen", _raise_disconnect)
    with pytest.raises(IncubatorClientError, match="connection failed"):
        client._request("GET", "/api/spechatch/v1/health")

    def _raise_oserror(*_args: object, **_kwargs: object) -> object:
        raise ConnectionResetError("Connection reset by peer")

    monkeypatch.setattr("urllib.request.urlopen", _raise_oserror)
    with pytest.raises(IncubatorClientError, match="connection failed"):
        client._request("GET", "/api/spechatch/v1/health")


def test_incubator_timeout_env_and_cli_override_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """BUG-0011 (AC-3, AC-4): SPECHATCH_TIMEOUT defaults to 30s and --timeout overrides it."""
    from spechatch.client import IncubatorClient, override_client_timeout
    from spechatch.config import load_project_config

    monkeypatch.delenv("SPECHATCH_TIMEOUT", raising=False)
    assert run_cli(["init", "--project", "timeoutdemo"], cwd=tmp_path) == 0
    config = load_project_config(tmp_path / "spechatch.project.yml")

    # AC-3: default 30.0s, overridden by SPECHATCH_TIMEOUT
    c_default = IncubatorClient.from_project(
        config, cwd=tmp_path, global_env=tmp_path / "no-global.env"
    )
    assert c_default.timeout == 30.0

    monkeypatch.setenv("SPECHATCH_TIMEOUT", "45")
    c_env = IncubatorClient.from_project(
        config, cwd=tmp_path, global_env=tmp_path / "no-global.env"
    )
    assert c_env.timeout == 45.0

    # AC-4: CLI context override beats SPECHATCH_TIMEOUT; explicit arg beats CLI override
    with override_client_timeout(60.0):
        c_cli = IncubatorClient.from_project(
            config, cwd=tmp_path, global_env=tmp_path / "no-global.env"
        )
        assert c_cli.timeout == 60.0
        c_explicit = IncubatorClient.from_project(
            config, cwd=tmp_path, global_env=tmp_path / "no-global.env", timeout=5.0
        )
        assert c_explicit.timeout == 5.0

    # AC-4: CLI validation rejects non-positive --timeout
    assert run_cli(["--timeout", "0", "verify"], cwd=tmp_path) == 1
    assert "--timeout must be a positive number" in capsys.readouterr().err

    assert run_cli(["test", "--timeout", "-5"], cwd=tmp_path) == 1
    assert "--timeout must be a positive number" in capsys.readouterr().err

    # AC-4: Global --timeout and `test --timeout` both propagate into IncubatorClient
    seen_timeouts: list[float] = []
    orig_from_project = IncubatorClient.from_project

    @classmethod  # type: ignore[misc]
    def _spy_from_project(
        cls: type[IncubatorClient], *args: object, **kwargs: object
    ) -> IncubatorClient:
        inst = orig_from_project(*args, **kwargs)  # type: ignore[arg-type]
        seen_timeouts.append(inst.timeout)
        return inst

    def _raise_timeout(*_args: object, **_kwargs: object) -> object:
        raise TimeoutError("timed out")

    monkeypatch.setattr(IncubatorClient, "from_project", _spy_from_project)
    monkeypatch.setattr("urllib.request.urlopen", _raise_timeout)

    assert run_cli(["--timeout", "65", "context"], cwd=tmp_path) == 1
    assert seen_timeouts[-1] == 65.0
    assert "timed out after 65s" in capsys.readouterr().err

    assert (
        run_cli(
            ["test", "ingest", "--junit", "missing.xml", "--remote", "--timeout", "75"],
            cwd=tmp_path,
        )
        == 1
    )
    capsys.readouterr()
