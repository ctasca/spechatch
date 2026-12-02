from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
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

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeResp:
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


def test_incubator_mgmt_cli_users_keys_projects_members_audit_and_rbac(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'mgmt.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "rootadmin")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "RootSecret123!")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", "shk_bootstrap_superuser_key_1234567890")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    monkeypatch.setenv("SPECHATCH_API_KEY", "shk_bootstrap_superuser_key_1234567890")
    clear_engine_cache()
    get_settings.cache_clear()

    empty_env = tmp_path / "empty.env"
    app = create_app(run_startup=True)
    with TestClient(app) as client:
        _bridge_urlopen(monkeypatch, client)

        # 1. Superuser cannot deactivate the last active superuser (409)
        assert (
            run_cli(
                ["incubator", "user", "deactivate", "rootadmin"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 1
        )
        assert "409" in capsys.readouterr().err

        # 2. Create regular user alice and list users
        assert (
            run_cli(
                [
                    "incubator",
                    "user",
                    "create",
                    "alice",
                    "--full-name",
                    "Alice Dev",
                    "--role",
                    "member",
                    "--password",
                    "AliceSecret123!",
                    "--json",
                ],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        alice = json.loads(capsys.readouterr().out)
        assert alice["username"] == "alice"
        assert alice["role"] == "member"

        assert (
            run_cli(["incubator", "user", "list", "--json"], cwd=tmp_path, global_env=empty_env)
            == 0
        )
        users = json.loads(capsys.readouterr().out)
        assert {u["username"] for u in users} == {"rootadmin", "alice"}

        # Update, deactivate, reactivate alice
        assert (
            run_cli(
                [
                    "incubator",
                    "user",
                    "update",
                    "alice",
                    "--full-name",
                    "Alice Senior",
                    "--json",
                ],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["full_name"] == "Alice Senior"

        assert (
            run_cli(
                ["incubator", "user", "deactivate", "alice", "--json"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["is_active"] is False

        assert (
            run_cli(
                ["incubator", "user", "activate", "alice", "--json"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["is_active"] is True

        # 3. Mint API key for alice, list keys
        assert (
            run_cli(
                [
                    "incubator",
                    "key",
                    "create",
                    "alice",
                    "--name",
                    "alice-laptop",
                    "--actor-type",
                    "human",
                    "--json",
                ],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        alice_key = json.loads(capsys.readouterr().out)
        assert alice_key["api_key"].startswith("shk_")

        assert (
            run_cli(
                ["incubator", "key", "list", "alice", "--json"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert len(json.loads(capsys.readouterr().out)) == 1

        # 4. Create, show, update, deactivate, reactivate project
        assert (
            run_cli(
                [
                    "incubator",
                    "project",
                    "create",
                    "billing",
                    "--name",
                    "Billing API",
                    "--description",
                    "Payments service",
                    "--json",
                ],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["slug"] == "billing"

        assert (
            run_cli(
                ["incubator", "project", "show", "billing", "--json"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["name"] == "Billing API"

        assert (
            run_cli(
                [
                    "incubator",
                    "project",
                    "update",
                    "billing",
                    "--name",
                    "Billing Core",
                    "--json",
                ],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["name"] == "Billing Core"

        assert (
            run_cli(
                ["incubator", "project", "deactivate", "billing", "--json"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["is_active"] is False

        assert (
            run_cli(
                ["incubator", "project", "activate", "billing", "--json"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["is_active"] is True

        # 5. Assign alice as developer, verify RBAC blocks alice from PATCH /projects/billing and PATCH /users
        assert (
            run_cli(
                [
                    "incubator",
                    "member",
                    "add",
                    "billing",
                    "alice",
                    "--role",
                    "developer",
                    "--json",
                ],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["role"] == "developer"

        # Test RBAC directly with alice's developer key
        r_proj_forbid = client.patch(
            "/api/spechatch/v1/projects/billing",
            json={"name": "Hijacked"},
            headers={"Authorization": f"Bearer {alice_key['api_key']}"},
        )
        assert r_proj_forbid.status_code == 403

        r_user_forbid = client.patch(
            f"/api/spechatch/v1/users/{alice['id']}",
            json={"role": "superuser"},
            headers={"Authorization": f"Bearer {alice_key['api_key']}"},
        )
        assert r_user_forbid.status_code == 403

        # Promote alice to project owner -> now PATCH /projects/billing succeeds!
        assert (
            run_cli(
                ["incubator", "member", "add", "billing", "alice", "--role", "owner"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        capsys.readouterr()
        r_proj_ok = client.patch(
            "/api/spechatch/v1/projects/billing",
            json={"description": "Owner-updated description"},
            headers={"Authorization": f"Bearer {alice_key['api_key']}"},
        )
        assert r_proj_ok.status_code == 200
        assert r_proj_ok.json()["description"] == "Owner-updated description"

        # List & remove member, revoke key, view audit log
        assert (
            run_cli(
                ["incubator", "member", "list", "billing", "--json"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        assert any(m["username"] == "alice" for m in json.loads(capsys.readouterr().out))

        assert (
            run_cli(
                ["incubator", "member", "remove", "billing", "alice"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        capsys.readouterr()

        assert (
            run_cli(
                ["incubator", "key", "revoke", alice_key["id"]],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        capsys.readouterr()

        assert (
            run_cli(
                ["incubator", "audit", "--limit", "20", "--json"],
                cwd=tmp_path,
                global_env=empty_env,
            )
            == 0
        )
        audit_events = json.loads(capsys.readouterr().out)
        actions = {e["action"] for e in audit_events}
        assert {"user.create", "user.update", "project.create", "project.update"}.issubset(actions)

    clear_engine_cache()
    get_settings.cache_clear()
