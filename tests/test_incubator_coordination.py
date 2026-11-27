from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache, get_db_engine, run_migrations
from spechatch.incubator.dependencies import bootstrap_superuser
from spechatch.incubator.events import get_event_bus
from spechatch.incubator.models import SpecLedgerRow
from spechatch.settings import get_settings


def _setup_auth_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, dict[str, str]]:
    db_url = f"sqlite:///{tmp_path / 'coord.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()
    run_migrations("head", database_url=db_url)

    engine = get_db_engine(db_url)
    with Session(engine) as session:
        bootstrap_superuser(
            session,
            username="admin",
            password="admin-password-123",
            bootstrap_api_key="shk_coord_admin_key",
        )

    client = TestClient(create_app(run_startup=False))
    admin_hdr = {"Authorization": "Bearer shk_coord_admin_key"}

    # Create project + maintainer (human & agent keys) + second developer
    assert (
        client.post(
            "/api/spechatch/v1/projects",
            headers=admin_hdr,
            json={"slug": "normify", "name": "Normify"},
        ).status_code
        == 201
    )

    alice = client.post(
        "/api/spechatch/v1/users",
        headers=admin_hdr,
        json={
            "username": "alice",
            "password": "password1234",
            "full_name": "Alice",
            "role": "member",
        },
    ).json()
    bob = client.post(
        "/api/spechatch/v1/users",
        headers=admin_hdr,
        json={"username": "bob", "password": "password1234", "full_name": "Bob", "role": "member"},
    ).json()

    assert (
        client.post(
            "/api/spechatch/v1/projects/normify/members",
            headers=admin_hdr,
            json={"user_id": alice["id"], "role": "maintainer"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/spechatch/v1/projects/normify/members",
            headers=admin_hdr,
            json={"user_id": bob["id"], "role": "developer"},
        ).status_code
        == 201
    )

    alice_human = client.post(
        f"/api/spechatch/v1/users/{alice['id']}/api-keys",
        headers=admin_hdr,
        json={"name": "alice-human", "actor_type": "human"},
    ).json()["api_key"]
    alice_agent = client.post(
        f"/api/spechatch/v1/users/{alice['id']}/api-keys",
        headers=admin_hdr,
        json={"name": "alice-agent", "actor_type": "agent"},
    ).json()["api_key"]
    bob_dev = client.post(
        f"/api/spechatch/v1/users/{bob['id']}/api-keys",
        headers=admin_hdr,
        json={"name": "bob-dev", "actor_type": "human"},
    ).json()["api_key"]

    return client, {
        "admin": "shk_coord_admin_key",
        "alice_human": alice_human,
        "alice_agent": alice_agent,
        "bob_dev": bob_dev,
    }


def test_human_checkpoints_revisions_leases_epics_context_and_sse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, keys = _setup_auth_env(tmp_path, monkeypatch)
    alice_h = {"Authorization": f"Bearer {keys['alice_human']}"}
    alice_a = {"Authorization": f"Bearer {keys['alice_agent']}"}
    bob_h = {"Authorization": f"Bearer {keys['bob_dev']}"}

    # Seed epic + 2 child specs (000002 depends on 000001)
    assert (
        client.post(
            "/api/spechatch/v1/projects/normify/roadmap",
            headers=alice_h,
            json={
                "spec_id": "E-0001",
                "kind": "epic",
                "title": "Auth Epic",
                "status": "in_progress",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/spechatch/v1/projects/normify/roadmap",
            headers=alice_h,
            json={
                "spec_id": "000001",
                "kind": "spec",
                "title": "Base Auth",
                "status": "done",
                "epic_id": "E-0001",
                "content_hash": "hash-1",
                "constitution_hash": "const-abc",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/spechatch/v1/projects/normify/roadmap",
            headers=alice_h,
            json={
                "spec_id": "000002",
                "kind": "spec",
                "title": "JWT Tokens",
                "status": "draft",
                "epic_id": "E-0001",
                "depends_on": ["000001"],
                "content_hash": "hash-2",
            },
        ).status_code
        == 200
    )

    # DAG cycle detection rejects cycle (000001 -> 000002 -> 000001)
    cycle_res = client.post(
        "/api/spechatch/v1/projects/normify/roadmap",
        headers=alice_h,
        json={
            "spec_id": "000001",
            "kind": "spec",
            "title": "Base Auth",
            "status": "done",
            "epic_id": "E-0001",
            "depends_on": ["000002"],
        },
    )
    assert cycle_res.status_code == 400
    assert "cycle" in cycle_res.json()["detail"].lower()

    # Human checkpoint: agent key is rejected (403); human maintainer succeeds (201)
    agent_apr = client.post(
        "/api/spechatch/v1/projects/normify/specs/000002/approvals",
        headers=alice_a,
        json={"phase": "plan"},
    )
    assert agent_apr.status_code == 403

    human_apr = client.post(
        "/api/spechatch/v1/projects/normify/specs/000002/approvals",
        headers=alice_h,
        json={"phase": "plan", "constitution_hash": "const-abc", "comment": "LGTM"},
    )
    assert human_apr.status_code == 201
    assert human_apr.json()["actor_type"] == "human"
    assert human_apr.json()["content_hash"] == "hash-2"

    # Epic progress & /next before lease: 000002 is unblocked and ready
    ep = client.get("/api/spechatch/v1/projects/normify/epics/E-0001", headers=bob_h).json()
    assert ep["total"] == 2
    assert ep["done"] == 1
    assert ep["ready"] == 1
    assert ep["derived_status"] == "in_progress"

    nxt = client.get("/api/spechatch/v1/projects/normify/epics/E-0001/next", headers=bob_h).json()
    assert [r["spec_id"] for r in nxt["ready"]] == ["000002"]

    # Soft advisory lease: alice claims 000002 -> bob gets 409; /next excludes leased spec
    c1 = client.post(
        "/api/spechatch/v1/projects/normify/specs/000002/claim",
        headers=alice_h,
        json={"ttl_seconds": 600},
    )
    assert c1.status_code == 200
    assert c1.json()["claimed_by"] == "alice"

    c_conflict = client.post(
        "/api/spechatch/v1/projects/normify/specs/000002/claim",
        headers=bob_h,
        json={"ttl_seconds": 600},
    )
    assert c_conflict.status_code == 409

    nxt_after = client.get(
        "/api/spechatch/v1/projects/normify/epics/E-0001/next", headers=bob_h
    ).json()
    assert nxt_after["ready"] == []

    # Expired lease auto-releases and allows bob to claim
    engine = get_db_engine()
    with Session(engine) as session:
        row = session.exec(select(SpecLedgerRow).where(SpecLedgerRow.spec_id == "000002")).one()
        row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=10)
        session.add(row)
        session.commit()

    c_bob = client.post(
        "/api/spechatch/v1/projects/normify/specs/000002/claim",
        headers=bob_h,
        json={"ttl_seconds": 600},
    )
    assert c_bob.status_code == 200
    assert c_bob.json()["claimed_by"] == "bob"

    # Explicit lease release
    rel = client.delete("/api/spechatch/v1/projects/normify/specs/000002/claim", headers=bob_h)
    assert rel.status_code == 200
    assert rel.json()["active"] is False

    # Living revision: revising done spec 000001 increments rev -> 2 and moves status -> in_progress
    rev = client.post(
        "/api/spechatch/v1/projects/normify/specs/000001/revise",
        headers=bob_h,
        json={
            "summary": "Add refresh token rotation",
            "added": ["Rotate refresh token on use"],
            "modified": ["Extend TTL to 7d"],
        },
    )
    assert rev.status_code == 201
    assert rev.json()["rev"] == 2
    assert rev.json()["added"] == ["Rotate refresh token on use"]

    # Context endpoint returns active specs, upstream deps, parent epic, and constitution hash
    ctx = client.get(
        "/api/spechatch/v1/projects/normify/context?spec_id=000002", headers=bob_h
    ).json()
    assert ctx["focus_spec"]["spec_id"] == "000002"
    assert ctx["parent_epic"]["epic_id"] == "E-0001"
    assert [u["spec_id"] for u in ctx["upstream_dependencies"]] == ["000001"]
    assert ctx["upstream_dependencies"][0]["status"] == "in_progress"
    assert ctx["constitution_hash"] == "const-abc"

    # Typed SSE endpoint streams buffered events cleanly with max_events
    sse = client.get(
        "/api/spechatch/v1/projects/normify/events?replay=5&max_events=2",
        headers=bob_h,
    )
    assert sse.status_code == 200
    assert "text/event-stream" in sse.headers["content-type"]
    assert "event: " in sse.text
    assert "data: " in sse.text

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()
