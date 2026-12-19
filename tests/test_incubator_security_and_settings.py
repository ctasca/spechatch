from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from spechatch.cli import run_cli
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache, get_db_engine, run_migrations
from spechatch.incubator.dependencies import bootstrap_superuser
from spechatch.settings import get_settings, load_settings


def test_prefixed_auth_enabled_cannot_override_server_auth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.delenv("SPECHATCH_ACME_AUTH_ENABLED", raising=False)

    global_env = tmp_path / "global.env"
    global_env.write_text("SPECHATCH_ACME_AUTH_ENABLED=false\n", encoding="utf-8")

    repo = tmp_path / "acme"
    (repo / ".spechatch").mkdir(parents=True)
    (repo / ".spechatch" / ".env").write_text(
        "SPECHATCH_ACME_AUTH_ENABLED=false\n", encoding="utf-8"
    )

    loaded = load_settings(cwd=repo, global_env=global_env, secret_prefix="ACME")
    assert loaded.auth_enabled is True

    # Even a prefixed process env var cannot disable server auth
    monkeypatch.setenv("SPECHATCH_ACME_AUTH_ENABLED", "false")
    loaded2 = load_settings(cwd=repo, global_env=global_env, secret_prefix="ACME")
    assert loaded2.auth_enabled is True


def test_serve_blocks_non_loopback_open_mode(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    get_settings.cache_clear()

    rc = run_cli(["serve", "--host", "0.0.0.0", "--port", "8787"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Refusing to bind '0.0.0.0'" in err
    assert "--auth" in err
    get_settings.cache_clear()


def test_serve_auth_flag_enables_auth_and_allows_non_loopback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os
    import sys
    import types

    calls: list[dict[str, object]] = []
    fake_uvicorn = types.ModuleType("uvicorn")

    def _fake_run(*args: object, **kwargs: object) -> None:
        calls.append({"args": args, "kwargs": kwargs, "auth_enabled": get_settings().auth_enabled})

    fake_uvicorn.run = _fake_run  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)

    # AC-1: Loopback with SPECHATCH_AUTH_ENABLED=false -> --auth enables auth
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    get_settings.cache_clear()
    rc = run_cli(["serve", "--auth"])
    assert rc == 0
    assert os.environ.get("SPECHATCH_AUTH_ENABLED") == "true"
    assert get_settings().auth_enabled is True
    assert len(calls) == 1
    assert calls[0]["auth_enabled"] is True
    assert calls[0]["kwargs"] == {
        "factory": True,
        "host": "127.0.0.1",
        "port": 8787,
        "reload": False,
    }

    # AC-2: Non-loopback bind with --auth succeeds without --allow-insecure-open-mode
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    get_settings.cache_clear()
    rc2 = run_cli(["serve", "--auth", "--host", "0.0.0.0", "--port", "9000"])
    assert rc2 == 0
    assert get_settings().auth_enabled is True
    assert len(calls) == 2
    assert calls[1]["auth_enabled"] is True
    assert calls[1]["kwargs"] == {
        "factory": True,
        "host": "0.0.0.0",
        "port": 9000,
        "reload": False,
    }
    get_settings.cache_clear()


def test_serve_auth_and_allow_insecure_open_mode_conflict(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import sys
    import types

    called = False
    fake_uvicorn = types.ModuleType("uvicorn")

    def _fake_run(*args: object, **kwargs: object) -> None:
        nonlocal called
        called = True

    fake_uvicorn.run = _fake_run  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    get_settings.cache_clear()

    rc = run_cli(["serve", "--auth", "--allow-insecure-open-mode"])
    assert rc == 1
    assert called is False
    assert "cannot be used together" in capsys.readouterr().err
    get_settings.cache_clear()


def test_serve_defaults_to_auth_enabled_and_allow_insecure_open_mode_opts_out(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """000108 (AC-2, AC-3): serve enables auth by default; --allow-insecure-open-mode opts out with warning."""
    import sys
    import types

    calls: list[dict[str, object]] = []
    fake_uvicorn = types.ModuleType("uvicorn")

    def _fake_run(*args: object, **kwargs: object) -> None:
        calls.append({"kwargs": kwargs, "auth_enabled": get_settings().auth_enabled})

    fake_uvicorn.run = _fake_run  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)

    # AC-2: Unset SPECHATCH_AUTH_ENABLED -> loopback and 0.0.0.0 both start with auth_enabled=True
    monkeypatch.delenv("SPECHATCH_AUTH_ENABLED", raising=False)
    get_settings.cache_clear()
    assert run_cli(["serve"]) == 0
    assert calls[-1]["auth_enabled"] is True
    assert calls[-1]["kwargs"] == {
        "factory": True,
        "host": "127.0.0.1",
        "port": 8787,
        "reload": False,
    }
    assert capsys.readouterr().err == ""

    assert run_cli(["serve", "--host", "0.0.0.0", "--port", "8787"]) == 0
    assert calls[-1]["auth_enabled"] is True
    assert capsys.readouterr().err == ""

    # AC-3: --allow-insecure-open-mode disables auth and emits a warning on stderr
    monkeypatch.delenv("SPECHATCH_AUTH_ENABLED", raising=False)
    get_settings.cache_clear()
    assert run_cli(["serve", "--allow-insecure-open-mode"]) == 0
    assert calls[-1]["auth_enabled"] is False
    err = capsys.readouterr().err
    assert "unauthenticated open mode" in err
    get_settings.cache_clear()


def test_admin_init_one_time_lock_and_working_api_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'admin_init.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    get_settings.cache_clear()
    clear_engine_cache()

    prompts = iter(["supersecret123", "supersecret123"])
    monkeypatch.setattr("spechatch.cli.getpass.getpass", lambda _p: next(prompts))

    rc = run_cli(["admin", "init", "--username", "carlo", "--full-name", "Carlo Tasca"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Created superuser 'carlo'" in out
    key_line = next(line for line in out.splitlines() if "shk_" in line)
    api_key = key_line.split("shk_", 1)[1].strip()
    full_key = f"shk_{api_key}"

    # Second run is blocked by one-time superuser lock
    rc2 = run_cli(["admin", "init", "--username", "other"])
    assert rc2 == 1
    assert "already exists" in capsys.readouterr().err

    # Generated key authenticates cleanly as human superuser
    client = TestClient(create_app(run_startup=False))
    me = client.get("/api/spechatch/v1/auth/me", headers={"Authorization": f"Bearer {full_key}"})
    assert me.status_code == 200
    assert me.json()["username"] == "carlo"
    assert me.json()["role"] == "superuser"
    assert me.json()["actor_type"] == "human"

    # Break-glass reset-password --rotate-key revokes old key and mints working new key
    prompts2 = iter(["newpassword999", "newpassword999"])
    monkeypatch.setattr("spechatch.cli.getpass.getpass", lambda _p: next(prompts2))
    assert run_cli(["admin", "reset-password", "carlo", "--rotate-key"]) == 0
    out_rot = capsys.readouterr().out
    rotated_key = (
        "shk_"
        + next(line for line in out_rot.splitlines() if "shk_" in line).split("shk_", 1)[1].strip()
    )

    assert (
        client.get(
            "/api/spechatch/v1/auth/me", headers={"Authorization": f"Bearer {full_key}"}
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/spechatch/v1/auth/me", headers={"Authorization": f"Bearer {rotated_key}"}
        ).status_code
        == 200
    )

    # Break-glass transfer-superuser deactivates carlo (revoking keys) & creates replacement bob
    prompts3 = iter(["bobpassword999", "bobpassword999"])
    monkeypatch.setattr("spechatch.cli.getpass.getpass", lambda _p: next(prompts3))
    assert (
        run_cli(
            [
                "admin",
                "transfer-superuser",
                "--from",
                "carlo",
                "--to",
                "bob",
                "--full-name",
                "Bob Admin",
            ]
        )
        == 0
    )
    out_tr = capsys.readouterr().out
    bob_key = (
        "shk_"
        + next(line for line in out_tr.splitlines() if "shk_" in line).split("shk_", 1)[1].strip()
    )

    assert (
        client.get(
            "/api/spechatch/v1/auth/me", headers={"Authorization": f"Bearer {rotated_key}"}
        ).status_code
        == 401
    )
    me_bob = client.get("/api/spechatch/v1/auth/me", headers={"Authorization": f"Bearer {bob_key}"})
    assert me_bob.status_code == 200
    assert me_bob.json()["username"] == "bob"
    assert me_bob.json()["role"] == "superuser"

    # Audit events recorded for init, reset_password, and transfer_superuser
    audit = client.get(
        "/api/spechatch/v1/audit", headers={"Authorization": f"Bearer {bob_key}"}
    ).json()
    actions = {a["action"] for a in audit}
    assert {"admin.init", "admin.reset_password", "admin.transfer_superuser"}.issubset(actions)

    clear_engine_cache()
    get_settings.cache_clear()


def test_db_backed_project_settings_rbac_and_lease_ttl_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_url = f"sqlite:///{tmp_path / 'proj_settings.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    get_settings.cache_clear()
    clear_engine_cache()
    run_migrations("head", database_url=db_url)

    engine = get_db_engine(db_url)
    with Session(engine) as session:
        bootstrap_superuser(
            session,
            username="admin",
            password="admin-password-123",
            bootstrap_api_key="shk_settings_admin",
        )

    client = TestClient(create_app(run_startup=False))
    admin_hdr = {"Authorization": "Bearer shk_settings_admin"}

    # Create project -> auto-creates default ProjectSettings
    assert (
        client.post(
            "/api/spechatch/v1/projects",
            headers=admin_hdr,
            json={"slug": "acme", "name": "Acme"},
        ).status_code
        == 201
    )

    # Create owner + maintainer users
    owner_u = client.post(
        "/api/spechatch/v1/users",
        headers=admin_hdr,
        json={
            "username": "owner1",
            "password": "password1234",
            "full_name": "Owner",
            "role": "member",
        },
    ).json()
    maint_u = client.post(
        "/api/spechatch/v1/users",
        headers=admin_hdr,
        json={
            "username": "maint1",
            "password": "password1234",
            "full_name": "Maint",
            "role": "member",
        },
    ).json()

    assert (
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            headers=admin_hdr,
            json={"user_id": owner_u["id"], "role": "owner"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            headers=admin_hdr,
            json={"user_id": maint_u["id"], "role": "maintainer"},
        ).status_code
        == 201
    )

    owner_key = client.post(
        f"/api/spechatch/v1/users/{owner_u['id']}/api-keys",
        headers=admin_hdr,
        json={"name": "owner-key", "actor_type": "human"},
    ).json()["api_key"]
    maint_key = client.post(
        f"/api/spechatch/v1/users/{maint_u['id']}/api-keys",
        headers=admin_hdr,
        json={"name": "maint-key", "actor_type": "human"},
    ).json()["api_key"]

    owner_hdr = {"Authorization": f"Bearer {owner_key}"}
    maint_hdr = {"Authorization": f"Bearer {maint_key}"}

    # Maintainer can read settings, but CANNOT update them (403)
    get_res = client.get("/api/spechatch/v1/projects/acme/settings", headers=maint_hdr)
    assert get_res.status_code == 200
    assert get_res.json()["enforcement_mode"] == "strict"
    assert get_res.json()["max_lease_ttl_seconds"] == 7200

    patch_forbidden = client.patch(
        "/api/spechatch/v1/projects/acme/settings",
        headers=maint_hdr,
        json={"enforcement_mode": "advisory"},
    )
    assert patch_forbidden.status_code == 403

    # Owner CAN update settings (lower max_lease_ttl_seconds to 600 and set active_constitution_hash)
    patch_ok = client.patch(
        "/api/spechatch/v1/projects/acme/settings",
        headers=owner_hdr,
        json={
            "default_lease_ttl_seconds": 300,
            "max_lease_ttl_seconds": 600,
            "active_constitution_hash": "const-db-999",
        },
    )
    assert patch_ok.status_code == 200
    assert patch_ok.json()["max_lease_ttl_seconds"] == 600

    # Claim exceeding project's DB max_lease_ttl_seconds (600) is rejected with 400
    assert (
        client.post(
            "/api/spechatch/v1/projects/acme/roadmap",
            headers=owner_hdr,
            json={"spec_id": "000001", "kind": "spec", "title": "Test", "status": "draft"},
        ).status_code
        == 200
    )
    too_long = client.post(
        "/api/spechatch/v1/projects/acme/specs/000001/claim",
        headers=maint_hdr,
        json={"ttl_seconds": 1800},
    )
    assert too_long.status_code == 400
    assert "exceeds project maximum" in too_long.json()["detail"]

    ok_claim = client.post(
        "/api/spechatch/v1/projects/acme/specs/000001/claim",
        headers=maint_hdr,
        json={"ttl_seconds": 600},
    )
    assert ok_claim.status_code == 200

    # Context surfaces DB active_constitution_hash
    ctx = client.get("/api/spechatch/v1/projects/acme/context", headers=maint_hdr).json()
    assert ctx["constitution_hash"] == "const-db-999"

    clear_engine_cache()
    get_settings.cache_clear()
