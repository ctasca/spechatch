from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.versioning import compute_next_calver, compute_next_semver


def test_semver_and_calver_calculations() -> None:
    assert compute_next_semver("0.43.0", "patch") == "0.43.1"
    assert compute_next_semver("0.43.0", "minor") == "0.44.0"
    assert compute_next_semver("0.43.0", "major") == "1.0.0"
    assert compute_next_semver("0.43.0", "v2.5.0") == "2.5.0"

    # Pre-release creation, increment, and graduation
    assert compute_next_semver("0.43.0", "patch", pre="rc") == "0.43.1-rc.1"
    assert compute_next_semver("0.43.1-rc.1", "patch", pre="rc") == "0.43.1-rc.2"
    assert compute_next_semver("0.43.1-rc.2", "patch") == "0.43.1"
    assert compute_next_semver("0.43.0", "minor", pre="beta") == "0.44.0-beta.1"

    # CalVer same-month increment vs new-month reset
    d = date(2026, 12, 2)
    assert compute_next_calver("0.43.0", today=d) == "2026.12.0"
    assert compute_next_calver("2026.11.4", today=d) == "2026.12.0"
    assert compute_next_calver("2026.12.0", today=d) == "2026.12.1"
    assert compute_next_calver("2026.12.9", today=d) == "2026.12.10"


def test_version_show_and_bump_across_polyglot_manifests(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "0.1.0"\n\n[tool.other]\nversion = "9.9.9"\n',
        encoding="utf-8",
    )
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "demo-web", "version": "0.1.0"}, indent=2) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "package-lock.json").write_text(
        json.dumps(
            {
                "name": "demo-web",
                "version": "0.1.0",
                "packages": {"": {"name": "demo-web", "version": "0.1.0"}},
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "Cargo.toml").write_text(
        '[package]\nname = "demo-rs"\nversion = "0.1.0"\n\n'
        '[dependencies]\nserde = { version = "1.0" }\n',
        encoding="utf-8",
    )
    (tmp_path / "VERSION").write_text("0.1.0\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "![Version](https://img.shields.io/badge/version-0.1.0-6366f1)\n",
        encoding="utf-8",
    )

    # 1. show --json
    assert run_cli(["version", "show", "--json"], cwd=tmp_path) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["version"] == "0.1.0"
    assert info["source"] == "pyproject.toml"
    assert set(info["manifests"]) == {
        "pyproject.toml",
        "package.json",
        "package-lock.json",
        "Cargo.toml",
        "VERSION",
        "README.md",
    }

    # 2. dry-run leaves files untouched
    assert run_cli(["version", "bump", "minor", "--dry-run", "--no-lock"], cwd=tmp_path) == 0
    out_dry = capsys.readouterr().out
    assert "[dry-run] Bumped version (semver): 0.1.0 -> 0.2.0" in out_dry
    assert 'version = "0.1.0"' in (tmp_path / "pyproject.toml").read_text(encoding="utf-8")

    # 3. real minor bump updates every manifest (and leaves [tool.other] untouched)
    assert run_cli(["version", "bump", "minor", "--no-lock", "--json"], cwd=tmp_path) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["previous"] == "0.1.0"
    assert res["current"] == "0.2.0"
    assert len(res["updated_files"]) == 6

    py_text = (tmp_path / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "0.2.0"' in py_text
    assert '[tool.other]\nversion = "9.9.9"' in py_text
    assert json.loads((tmp_path / "package.json").read_text(encoding="utf-8"))["version"] == "0.2.0"
    lock_data = json.loads((tmp_path / "package-lock.json").read_text(encoding="utf-8"))
    assert lock_data["version"] == "0.2.0"
    assert lock_data["packages"][""]["version"] == "0.2.0"
    assert 'version = "0.2.0"' in (tmp_path / "Cargo.toml").read_text(encoding="utf-8")
    assert (tmp_path / "VERSION").read_text(encoding="utf-8") == "0.2.0\n"
    assert "badge/version-0.2.0-6366f1" in (tmp_path / "README.md").read_text(encoding="utf-8")


def test_version_bump_prerelease_badge_escaping_calver_and_monorepo_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sub = tmp_path / "web"
    sub.mkdir()
    (sub / "package.json").write_text('{"name": "web", "version": "1.0.0"}\n', encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "![Version](https://img.shields.io/badge/version-1.0.0-blue)\n", encoding="utf-8"
    )

    assert (
        run_cli(
            [
                "version",
                "bump",
                "patch",
                "--pre",
                "rc",
                "--file",
                "web/package.json",
                "--file",
                "README.md",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    assert json.loads((sub / "package.json").read_text(encoding="utf-8"))["version"] == "1.0.1-rc.1"
    # Shields.io hyphen escaping
    assert "badge/version-1.0.1--rc.1-blue" in (tmp_path / "README.md").read_text(encoding="utf-8")

    # CalVer bump
    assert (
        run_cli(
            ["version", "bump", "--calver", "--file", "web/package.json"],
            cwd=tmp_path,
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "Bumped version (calver):" in out
    calver = json.loads((sub / "package.json").read_text(encoding="utf-8"))["version"]
    assert calver.endswith(".0")


def test_version_errors_on_missing_manifests_and_bad_target(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["version", "show"], cwd=tmp_path) == 1
    assert "No supported version manifests found" in capsys.readouterr().err

    (tmp_path / "VERSION").write_text("0.1.0\n", encoding="utf-8")
    assert run_cli(["version", "bump", "not-a-version"], cwd=tmp_path) == 1
    assert "Invalid version target" in capsys.readouterr().err


def test_incubator_atomic_version_bump_idempotency_webhook_and_cli_remote(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import io
    import urllib.error
    import urllib.request
    from typing import Any

    from fastapi.testclient import TestClient

    from spechatch.incubator.app import create_app
    from spechatch.incubator.database import clear_engine_cache
    from spechatch.settings import get_settings

    db_url = f"sqlite:///{tmp_path / 'ver_inc.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "false")
    clear_engine_cache()
    get_settings.cache_clear()

    # Capture webhook dispatches cleanly via urllib.request.urlopen
    dispatched: list[dict[str, Any]] = []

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

    app = create_app(run_startup=True)
    with TestClient(app) as client:

        def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeResp:
            if req.full_url.startswith("https://example.com/hook"):
                dispatched.append(
                    {
                        "url": req.full_url,
                        "body": json.loads((req.data or b"{}").decode("utf-8")),
                        "headers": dict(req.header_items()),
                    }
                )
                return _FakeResp(b"ok", 200)
            path = req.full_url.replace("http://127.0.0.1:8787", "")
            resp = client.request(
                req.get_method(),
                path,
                content=req.data,
                headers=dict(req.header_items()),
            )
            if resp.status_code >= 400:
                raise urllib.error.HTTPError(
                    req.full_url,
                    resp.status_code,
                    "err",
                    {},  # type: ignore[arg-type]
                    io.BytesIO(resp.content),
                )
            return _FakeResp(resp.content, resp.status_code)

        monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

        # Create project first
        rp = client.post(
            "/api/spechatch/v1/projects",
            json={"slug": "vdemo", "name": "Version Demo"},
        )
        assert rp.status_code == 201

        # 1. Initial GET /version is None
        r0 = client.get("/api/spechatch/v1/projects/vdemo/version")
        assert r0.status_code == 200
        assert r0.json()["current_version"] is None

        # Register a webhook subscribed to version.bumped
        rw = client.post(
            "/api/spechatch/v1/projects/vdemo/webhooks",
            json={
                "url": "https://example.com/hook",
                "events": ["version.bumped"],
                "payload_format": "json",
            },
        )
        assert rw.status_code == 201

        # 2. Dev A bumps minor from local_version=0.44.0 -> 0.45.0
        r1 = client.post(
            "/api/spechatch/v1/projects/vdemo/version/bump",
            json={"target": "minor", "scheme": "semver", "local_version": "0.44.0"},
            headers={"Idempotency-Key": "dev-a-bump-1"},
        )
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["previous"] == "0.44.0"
        assert b1["current"] == "0.45.0"
        assert b1["reused"] is False

        # Replaying Dev A's Idempotency-Key reuses 0.45.0
        r1_replay = client.post(
            "/api/spechatch/v1/projects/vdemo/version/bump",
            json={"target": "minor", "scheme": "semver", "local_version": "0.44.0"},
            headers={"Idempotency-Key": "dev-a-bump-1"},
        )
        assert r1_replay.status_code == 200
        assert r1_replay.json()["current"] == "0.45.0"
        assert r1_replay.json()["reused"] is True

        # 3. Dev B also starts from stale local_version=0.44.0 -> gets 0.46.0 (no collision!)
        r2 = client.post(
            "/api/spechatch/v1/projects/vdemo/version/bump",
            json={"target": "minor", "scheme": "semver", "local_version": "0.44.0"},
            headers={"Idempotency-Key": "dev-b-bump-1"},
        )
        assert r2.status_code == 200
        assert r2.json()["previous"] == "0.45.0"
        assert r2.json()["current"] == "0.46.0"

        # Webhook received version.bumped events
        assert len(dispatched) == 2
        assert dispatched[0]["body"]["event"] == "version.bumped"
        assert dispatched[1]["body"]["data"]["current"] == "0.46.0"

        # 4. CLI --remote tests
        repo = tmp_path / "repo"
        repo.mkdir()
        empty_env = tmp_path / "empty.env"
        assert run_cli(["init", "--project", "vdemo"], cwd=repo, global_env=empty_env) == 0
        (repo / "VERSION").write_text("0.44.0\n", encoding="utf-8")
        capsys.readouterr()

        # version show --remote flags drift (local=0.44.0 vs incubator=0.46.0)
        assert (
            run_cli(["version", "show", "--remote", "--json"], cwd=repo, global_env=empty_env) == 0
        )
        show_data = json.loads(capsys.readouterr().out)
        assert show_data["version"] == "0.44.0"
        assert show_data["remote_version"] == "0.46.0"
        assert show_data["drifted"] is True

        # version bump patch --remote allocates 0.46.1 from Incubator and writes VERSION
        assert (
            run_cli(
                ["version", "bump", "patch", "--remote", "--json"],
                cwd=repo,
                global_env=empty_env,
            )
            == 0
        )
        bump_data = json.loads(capsys.readouterr().out)
        assert bump_data["current"] == "0.46.1"
        assert bump_data["remote_allocated"] is True
        assert (repo / "VERSION").read_text(encoding="utf-8") == "0.46.1\n"

    clear_engine_cache()
    get_settings.cache_clear()
