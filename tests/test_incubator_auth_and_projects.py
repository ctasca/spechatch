from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
from spechatch.settings import get_settings


def _setup_server_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    auth_enabled: bool = True,
    bootstrap_key: str = "shk_bootstrap_admin_secret_key_0001",
) -> TestClient:
    db_url = f"sqlite:///{tmp_path / 'incubator.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true" if auth_enabled else "false")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "supersecretpass")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", bootstrap_key)
    get_settings.cache_clear()
    clear_engine_cache()
    return TestClient(create_app(run_startup=True))


def test_auth_rbac_projects_api_keys_and_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin_key = "shk_bootstrap_admin_secret_key_0001"
    admin_headers = {"Authorization": f"Bearer {admin_key}"}

    with _setup_server_env(
        tmp_path, monkeypatch, auth_enabled=True, bootstrap_key=admin_key
    ) as client:
        # Health is unauthenticated
        r = client.get("/api/spechatch/v1/health")
        assert r.status_code == 200
        health_body = r.json()
        assert health_body["status"] == "ok"
        assert health_body["auth_enabled"] is True
        assert health_body["db_status"] == "ok"

        # OpenAPI schema exposes BearerAuth for Swagger UI Authorize button
        openapi = client.get("/openapi.json").json()
        schemes = openapi.get("components", {}).get("securitySchemes", {})
        assert "BearerAuth" in schemes
        assert schemes["BearerAuth"]["scheme"] == "bearer"

        # Protected endpoint without token returns 401
        assert client.get("/api/spechatch/v1/auth/me").status_code == 401

        # Superuser authenticates cleanly
        me = client.get("/api/spechatch/v1/auth/me", headers=admin_headers)
        assert me.status_code == 200
        assert me.json()["username"] == "admin"
        assert me.json()["role"] == "superuser"
        assert me.json()["actor_type"] == "human"

        # Create developer user Alice
        r_user = client.post(
            "/api/spechatch/v1/users",
            headers=admin_headers,
            json={
                "username": "alice",
                "password": "alicepassword123",
                "full_name": "Alice Dev",
                "role": "member",
            },
        )
        assert r_user.status_code == 201
        alice_id = r_user.json()["id"]

        # Duplicate username returns 409
        assert (
            client.post(
                "/api/spechatch/v1/users",
                headers=admin_headers,
                json={
                    "username": "alice",
                    "password": "alicepassword123",
                    "full_name": "Alice Dup",
                },
            ).status_code
            == 409
        )

        # Issue human API key + agent API key + expired API key for Alice
        r_key = client.post(
            f"/api/spechatch/v1/users/{alice_id}/api-keys",
            headers=admin_headers,
            json={"name": "alice-laptop", "actor_type": "human"},
        )
        assert r_key.status_code == 201
        alice_key = r_key.json()["api_key"]
        alice_key_id = r_key.json()["id"]
        assert alice_key.startswith("shk_")
        alice_headers = {"Authorization": f"Bearer {alice_key}"}

        r_agent_key = client.post(
            f"/api/spechatch/v1/users/{alice_id}/api-keys",
            headers=admin_headers,
            json={"name": "alice-agent", "actor_type": "agent"},
        )
        assert r_agent_key.status_code == 201
        agent_headers = {"Authorization": f"Bearer {r_agent_key.json()['api_key']}"}

        expired_ts = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
        r_exp = client.post(
            f"/api/spechatch/v1/users/{alice_id}/api-keys",
            headers=admin_headers,
            json={"name": "expired-key", "actor_type": "ci", "expires_at": expired_ts},
        )
        assert r_exp.status_code == 201
        assert (
            client.get(
                "/api/spechatch/v1/auth/me",
                headers={"Authorization": f"Bearer {r_exp.json()['api_key']}"},
            ).status_code
            == 401
        )

        # Agent key propagates actor_type="agent"
        agent_me = client.get("/api/spechatch/v1/auth/me", headers=agent_headers)
        assert agent_me.status_code == 200
        assert agent_me.json()["actor_type"] == "agent"

        # List API keys never exposes plaintext key
        listed_keys = client.get(
            f"/api/spechatch/v1/users/{alice_id}/api-keys",
            headers=alice_headers,
        )
        assert listed_keys.status_code == 200
        assert all("api_key" not in item for item in listed_keys.json())

        # Superuser creates two projects: alpha and beta
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                headers=admin_headers,
                json={"slug": "alpha", "name": "Alpha Service"},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                headers=admin_headers,
                json={"slug": "beta", "name": "Beta Service"},
            ).status_code
            == 201
        )

        # Alice cannot create projects (403)
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                headers=alice_headers,
                json={"slug": "gamma", "name": "Gamma"},
            ).status_code
            == 403
        )

        # Assign Alice as developer on alpha only
        r_mem = client.post(
            "/api/spechatch/v1/projects/alpha/members",
            headers=admin_headers,
            json={"user_id": alice_id, "role": "developer"},
        )
        assert r_mem.status_code == 201

        # Alice sees only alpha, can access alpha, gets 403 on beta
        r_projs = client.get("/api/spechatch/v1/projects", headers=alice_headers)
        assert r_projs.status_code == 200
        assert [p["slug"] for p in r_projs.json()] == ["alpha"]
        assert (
            client.get("/api/spechatch/v1/projects/alpha", headers=alice_headers).status_code == 200
        )
        assert (
            client.get("/api/spechatch/v1/projects/beta", headers=alice_headers).status_code == 403
        )

        # Revoke Alice's laptop key -> subsequent request fails with 401
        assert (
            client.delete(
                f"/api/spechatch/v1/api-keys/{alice_key_id}",
                headers=alice_headers,
            ).status_code
            == 204
        )
        assert client.get("/api/spechatch/v1/auth/me", headers=alice_headers).status_code == 401

        # Superuser can inspect audit trail
        r_audit = client.get("/api/spechatch/v1/audit", headers=admin_headers)
        assert r_audit.status_code == 200
        actions = {ev["action"] for ev in r_audit.json()}
        assert {
            "user.create",
            "api_key.create",
            "api_key.revoke",
            "project.create",
            "project.member.assign",
        }.issubset(actions)

    clear_engine_cache()
    get_settings.cache_clear()


def test_open_mode_allows_local_solo_usage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _setup_server_env(tmp_path, monkeypatch, auth_enabled=False) as client:
        me = client.get("/api/spechatch/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["username"] == "anonymous"
        assert me.json()["auth_method"] == "anonymous"

        r_proj = client.post(
            "/api/spechatch/v1/projects",
            json={"slug": "solo", "name": "Solo Project"},
        )
        assert r_proj.status_code == 201

    clear_engine_cache()
    get_settings.cache_clear()
