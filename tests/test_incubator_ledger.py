from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
from spechatch.settings import get_settings


def _make_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    auth_enabled: bool = True,
    bootstrap_key: str = "shk_ledger_admin_secret_0001",
) -> TestClient:
    db_url = f"sqlite:///{tmp_path / 'ledger.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true" if auth_enabled else "false")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "adminpassword123")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", bootstrap_key)
    get_settings.cache_clear()
    clear_engine_cache()
    return TestClient(create_app(run_startup=True))


def test_atomic_idempotent_ids_roadmap_tests_abandon_and_rbac(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin_key = "shk_ledger_admin_secret_0001"
    admin_headers = {"Authorization": f"Bearer {admin_key}"}

    with _make_client(tmp_path, monkeypatch, auth_enabled=True, bootstrap_key=admin_key) as client:
        # Create project + developer + viewer
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                headers=admin_headers,
                json={"slug": "acme", "name": "Acme"},
            ).status_code
            == 201
        )
        dev_id = client.post(
            "/api/spechatch/v1/users",
            headers=admin_headers,
            json={"username": "dev", "password": "devpassword123", "full_name": "Dev"},
        ).json()["id"]
        viewer_id = client.post(
            "/api/spechatch/v1/users",
            headers=admin_headers,
            json={"username": "viewer", "password": "viewerpassword1", "full_name": "Viewer"},
        ).json()["id"]

        client.post(
            "/api/spechatch/v1/projects/acme/members",
            headers=admin_headers,
            json={"user_id": dev_id, "role": "developer"},
        )
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            headers=admin_headers,
            json={"user_id": viewer_id, "role": "viewer"},
        )

        dev_key = client.post(
            f"/api/spechatch/v1/users/{dev_id}/api-keys",
            headers=admin_headers,
            json={"name": "dev-cli", "actor_type": "human"},
        ).json()["api_key"]
        viewer_key = client.post(
            f"/api/spechatch/v1/users/{viewer_id}/api-keys",
            headers=admin_headers,
            json={"name": "viewer-cli", "actor_type": "human"},
        ).json()["api_key"]

        dev_headers = {"Authorization": f"Bearer {dev_key}"}
        viewer_headers = {"Authorization": f"Bearer {viewer_key}"}

        # Missing Idempotency-Key returns 400
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/ids",
                headers=dev_headers,
                json={"counter_name": "global"},
            ).status_code
            == 400
        )

        # Viewer gets 403 on POST /ids
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/ids",
                headers={**viewer_headers, "Idempotency-Key": "k-viewer"},
                json={"counter_name": "global"},
            ).status_code
            == 403
        )

        # Allocate ID + idempotent retry returns exact same ID
        r1 = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "req-001"},
            json={"counter_name": "global", "prefix": "", "start": 1, "pad": 6, "step": 1},
        )
        assert r1.status_code == 201
        assert r1.json() == {"id": "000001", "counter_name": "global", "reused": False}

        r1_retry = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "req-001"},
            json={"counter_name": "global", "prefix": "", "start": 1, "pad": 6, "step": 1},
        )
        assert r1_retry.status_code == 201
        assert r1_retry.json() == {"id": "000001", "counter_name": "global", "reused": True}

        # Concurrent allocations produce strictly unique IDs
        def _alloc(idx: int) -> str:
            resp = client.post(
                "/api/spechatch/v1/projects/acme/ids",
                headers={**dev_headers, "Idempotency-Key": f"concurrent-{idx}"},
                json={"counter_name": "global", "prefix": "", "start": 1, "pad": 6, "step": 1},
            )
            assert resp.status_code == 201
            return str(resp.json()["id"])

        with ThreadPoolExecutor(max_workers=6) as pool:
            ids = list(pool.map(_alloc, range(10)))
        assert len(set(ids)) == 10
        assert sorted(ids) == [f"{n:06d}" for n in range(2, 12)]

        # Upsert roadmap row + viewer can read it
        r_up = client.post(
            "/api/spechatch/v1/projects/acme/roadmap",
            headers=dev_headers,
            json={
                "spec_id": "000001",
                "kind": "spec",
                "title": "Core Engine",
                "status": "in_progress",
                "content_hash": "abcdef0123456789",
                "tasks_done": 2,
                "tasks_total": 4,
            },
        )
        assert r_up.status_code == 200
        assert r_up.json()["spec_id"] == "000001"

        r_rm = client.get("/api/spechatch/v1/projects/acme/roadmap", headers=viewer_headers)
        assert r_rm.status_code == 200
        assert len(r_rm.json()) == 1

        # Record test run bound to content_hash
        r_test = client.post(
            "/api/spechatch/v1/projects/acme/specs/000001/tests",
            headers=dev_headers,
            json={
                "result": "pass",
                "content_hash": "abcdef0123456789",
                "commit_sha": "deadbeef",
                "executed_count": 12,
                "failed_count": 0,
            },
        )
        assert r_test.status_code == 201
        assert r_test.json()["result"] == "pass"

        # Abandon spec 000001 -> marked abandoned, ID is never reused
        r_ab = client.post(
            "/api/spechatch/v1/projects/acme/specs/000001/abandon",
            headers=dev_headers,
        )
        assert r_ab.status_code == 200
        assert r_ab.json()["status"] == "abandoned"
        assert r_ab.json()["abandoned_at"] is not None

        # Next ID is 000012 (never reuses 000001)
        r_next = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "after-abandon"},
            json={"counter_name": "global"},
        )
        assert r_next.json()["id"] == "000012"

        # Bootstrap advances counters past seeded values
        r_boot = client.post(
            "/api/spechatch/v1/projects/acme/bootstrap",
            headers=admin_headers,
            json={
                "counters": [
                    {
                        "counter_name": "bugfix",
                        "prefix": "BUG-",
                        "next_value": 5,
                        "pad": 4,
                        "step": 1,
                    }
                ],
                "specs": [
                    {
                        "spec_id": "BUG-0004",
                        "kind": "bugfix",
                        "title": "Old Bug",
                        "status": "done",
                        "version": "0.1.1",
                    }
                ],
            },
        )
        assert r_boot.status_code == 200
        assert r_boot.json()["counters_seeded"] == 1
        assert r_boot.json()["specs_upserted"] == 1

        r_bug = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "bug-after-boot"},
            json={"counter_name": "bugfix", "prefix": "BUG-", "start": 1, "pad": 4, "step": 1},
        )
        assert r_bug.json()["id"] == "BUG-0005"

        # Existing 'anonymous' owner is upgraded to authenticated principal on re-upsert
        r_anon = client.post(
            "/api/spechatch/v1/projects/acme/roadmap",
            headers=dev_headers,
            json={
                "spec_id": "000099",
                "kind": "spec",
                "title": "Anon Spec",
                "status": "draft",
                "owner": "anonymous",
            },
        )
        assert r_anon.status_code == 200
        assert r_anon.json()["owner"] == "anonymous"

        r_upgraded = client.post(
            "/api/spechatch/v1/projects/acme/roadmap",
            headers=dev_headers,
            json={
                "spec_id": "000099",
                "kind": "spec",
                "title": "Anon Spec",
                "status": "in_progress",
            },
        )
        assert r_upgraded.status_code == 200
        assert r_upgraded.json()["owner"] == "dev"

        # BUG-0005: upserting 000099 via /roadmap advances the 'global' counter -> next ID is 000100
        r_after_upsert = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "after-roadmap-upsert"},
            json={"counter_name": "global", "prefix": "", "start": 1, "pad": 6, "step": 1},
        )
        assert r_after_upsert.status_code == 201
        assert r_after_upsert.json()["id"] == "000100"

        # BUG-0005: allocate_id floors against existing SpecLedgerRow even before counter exists
        r_bs_up = client.post(
            "/api/spechatch/v1/projects/acme/roadmap",
            headers=dev_headers,
            json={
                "spec_id": "BS-0007",
                "kind": "brainstorm",
                "title": "Existing Brainstorm",
                "status": "draft",
            },
        )
        assert r_bs_up.status_code == 200
        r_bs_alloc = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "bs-after-ledger"},
            json={"counter_name": "brainstorm", "prefix": "BS-", "start": 1, "pad": 4, "step": 1},
        )
        assert r_bs_alloc.status_code == 201
        assert r_bs_alloc.json()["id"] == "BS-0008"

        # BUG-0005: stale idempotency record below payload.start is healed instead of colliding
        r_healed = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "after-abandon"},
            json={"counter_name": "global", "prefix": "", "start": 105, "pad": 6, "step": 1},
        )
        assert r_healed.status_code == 201
        assert r_healed.json()["id"] == "000105"
        assert r_healed.json()["reused"] is False

    clear_engine_cache()
    get_settings.cache_clear()


def test_counter_prefix_sync_and_reconcile_prune_with_rbac(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers 000058 AC-1 through AC-4: prefix/pad sync on POST /ids, POST /reconcile dry-run & live prune, and RBAC."""
    admin_key = "shk_reconcile_admin_secret_0001"
    admin_headers = {"Authorization": f"Bearer {admin_key}"}

    with _make_client(tmp_path, monkeypatch, auth_enabled=True, bootstrap_key=admin_key) as client:
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                headers=admin_headers,
                json={"slug": "acme", "name": "Acme"},
            ).status_code
            == 201
        )
        dev_id = client.post(
            "/api/spechatch/v1/users",
            headers=admin_headers,
            json={"username": "dev", "password": "devpassword123", "full_name": "Dev"},
        ).json()["id"]
        maint_id = client.post(
            "/api/spechatch/v1/users",
            headers=admin_headers,
            json={"username": "maint", "password": "maintpassword123", "full_name": "Maint"},
        ).json()["id"]
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            headers=admin_headers,
            json={"user_id": dev_id, "role": "developer"},
        )
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            headers=admin_headers,
            json={"user_id": maint_id, "role": "maintainer"},
        )
        dev_key = client.post(
            f"/api/spechatch/v1/users/{dev_id}/api-keys",
            headers=admin_headers,
            json={"name": "dev-cli", "actor_type": "human"},
        ).json()["api_key"]
        maint_key = client.post(
            f"/api/spechatch/v1/users/{maint_id}/api-keys",
            headers=admin_headers,
            json={"name": "maint-cli", "actor_type": "human"},
        ).json()["api_key"]
        dev_headers = {"Authorization": f"Bearer {dev_key}"}
        maint_headers = {"Authorization": f"Bearer {maint_key}"}

        # Seed a stale unprefixed counter for nice-to-have (prefix="", pad=6, next=58)
        r_old = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "nth-legacy-58"},
            json={"counter_name": "nice-to-have", "prefix": "", "start": 58, "pad": 6, "step": 1},
        )
        assert r_old.status_code == 201
        assert r_old.json()["id"] == "000058"

        # AC-1: Subsequent allocation with updated prefix="NTH-", pad=4 syncs the counter and allocates NTH-0001
        r_new = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "nth-prefixed-1"},
            json={
                "counter_name": "nice-to-have",
                "prefix": "NTH-",
                "start": 1,
                "pad": 4,
                "step": 1,
            },
        )
        assert r_new.status_code == 201
        assert r_new.json()["id"] == "NTH-0001"
        assert r_new.json()["reused"] is False

        # Upsert both 000058 (orphan) and NTH-0001 (canonical) into the ledger,
        # and attach a test run + approval + revision to the orphan 000058 to verify FK-safe deletion.
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/roadmap",
                headers=dev_headers,
                json={
                    "spec_id": "000058",
                    "kind": "nice-to-have",
                    "title": "Stale Unprefixed NTH",
                    "status": "draft",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/roadmap",
                headers=dev_headers,
                json={
                    "spec_id": "NTH-0001",
                    "kind": "nice-to-have",
                    "title": "Canonical NTH",
                    "status": "draft",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/specs/000058/tests",
                headers=dev_headers,
                json={
                    "result": "pass",
                    "content_hash": "abcdef0123456789",
                    "commit_sha": "deadbeef",
                    "executed_count": 1,
                    "failed_count": 0,
                },
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/specs/000058/approvals",
                headers=maint_headers,
                json={"phase": "specify", "comment": "temp"},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/specs/000058/revise",
                headers=dev_headers,
                json={"summary": "temp rev"},
            ).status_code
            == 201
        )

        reconcile_payload = {
            "valid_spec_ids": ["NTH-0001"],
            "counters": [
                {
                    "counter_name": "nice-to-have",
                    "prefix": "NTH-",
                    "next_value": 2,
                    "pad": 4,
                    "step": 1,
                },
                {
                    "counter_name": "global",
                    "prefix": "",
                    "next_value": 1,
                    "pad": 6,
                    "step": 1,
                },
            ],
            "dry_run": True,
        }

        # AC-4: Developer role is rejected with 403 Forbidden
        r_dev_denied = client.post(
            "/api/spechatch/v1/projects/acme/reconcile",
            headers=dev_headers,
            json=reconcile_payload,
        )
        assert r_dev_denied.status_code == 403

        # AC-2: Maintainer dry-run previews orphan without deleting it
        r_dry = client.post(
            "/api/spechatch/v1/projects/acme/reconcile",
            headers=maint_headers,
            json=reconcile_payload,
        )
        assert r_dry.status_code == 200
        dry_data = r_dry.json()
        assert dry_data["dry_run"] is True
        assert dry_data["pruned_spec_ids"] == ["000058"]
        # Verify 000058 still exists after dry-run
        roadmap_before = client.get(
            "/api/spechatch/v1/projects/acme/roadmap", headers=maint_headers
        ).json()
        assert {row["spec_id"] for row in roadmap_before} == {"000058", "NTH-0001"}

        # AC-3: Live reconcile deletes 000058 (+ dependent rows) and reconciles counters
        r_live = client.post(
            "/api/spechatch/v1/projects/acme/reconcile",
            headers=maint_headers,
            json={**reconcile_payload, "dry_run": False},
        )
        assert r_live.status_code == 200
        live_data = r_live.json()
        assert live_data["dry_run"] is False
        assert live_data["pruned_spec_ids"] == ["000058"]
        assert "global" in live_data["counters_updated"]
        roadmap_after = client.get(
            "/api/spechatch/v1/projects/acme/roadmap", headers=maint_headers
        ).json()
        assert {row["spec_id"] for row in roadmap_after} == {"NTH-0001"}

        # Next allocation on nice-to-have returns NTH-0002 cleanly
        r_next = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "nth-after-reconcile"},
            json={
                "counter_name": "nice-to-have",
                "prefix": "NTH-",
                "start": 1,
                "pad": 4,
                "step": 1,
            },
        )
        assert r_next.status_code == 201
        assert r_next.json()["id"] == "NTH-0002"

    clear_engine_cache()
    get_settings.cache_clear()


def test_bulk_roadmap_upsert_diff_skip_cycles_and_rbac(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers 000059 AC-1 through AC-4: bulk create, diff-skip unchanged, partial update, cycle 400 rollback, and viewer 403."""
    admin_key = "shk_bulk_admin_secret_0001"
    admin_headers = {"Authorization": f"Bearer {admin_key}"}

    with _make_client(tmp_path, monkeypatch, auth_enabled=True, bootstrap_key=admin_key) as client:
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                headers=admin_headers,
                json={"slug": "acme", "name": "Acme"},
            ).status_code
            == 201
        )
        dev_id = client.post(
            "/api/spechatch/v1/users",
            headers=admin_headers,
            json={"username": "dev", "password": "devpassword123", "full_name": "Dev"},
        ).json()["id"]
        viewer_id = client.post(
            "/api/spechatch/v1/users",
            headers=admin_headers,
            json={"username": "viewer", "password": "viewerpassword1", "full_name": "Viewer"},
        ).json()["id"]
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            headers=admin_headers,
            json={"user_id": dev_id, "role": "developer"},
        )
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            headers=admin_headers,
            json={"user_id": viewer_id, "role": "viewer"},
        )
        dev_key = client.post(
            f"/api/spechatch/v1/users/{dev_id}/api-keys",
            headers=admin_headers,
            json={"name": "dev-cli", "actor_type": "human"},
        ).json()["api_key"]
        viewer_key = client.post(
            f"/api/spechatch/v1/users/{viewer_id}/api-keys",
            headers=admin_headers,
            json={"name": "viewer-cli", "actor_type": "human"},
        ).json()["api_key"]
        dev_headers = {"Authorization": f"Bearer {dev_key}"}
        viewer_headers = {"Authorization": f"Bearer {viewer_key}"}

        # AC-4: Viewer is rejected with 403 Forbidden
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/roadmap/bulk",
                headers=viewer_headers,
                json={"specs": []},
            ).status_code
            == 403
        )

        # Empty batch succeeds cleanly
        r_empty = client.post(
            "/api/spechatch/v1/projects/acme/roadmap/bulk",
            headers=dev_headers,
            json={"specs": []},
        )
        assert r_empty.status_code == 200
        assert r_empty.json() == {
            "project_slug": "acme",
            "total": 0,
            "created": 0,
            "updated": 0,
            "unchanged": 0,
        }

        # Seed a global counter so we can verify bulk upsert advances it
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/ids",
                headers={**dev_headers, "Idempotency-Key": "seed-global-1"},
                json={"counter_name": "global", "prefix": "", "start": 1, "pad": 6, "step": 1},
            ).status_code
            == 201
        )

        # AC-1: Bulk create 2 specs (with duplicate spec_id deduplicated last-write-wins)
        batch = {
            "specs": [
                {
                    "spec_id": "000010",
                    "kind": "spec",
                    "title": "First Title",
                    "status": "draft",
                },
                {
                    "spec_id": "000010",
                    "kind": "spec",
                    "title": "Final Title",
                    "status": "done",
                    "version": "0.10.0",
                },
                {
                    "spec_id": "000011",
                    "kind": "spec",
                    "title": "Second Spec",
                    "status": "wont_fix",
                    "depends_on": ["000010"],
                    "closed_reason": "Out of scope for core CLI.",
                },
            ]
        }
        r_create = client.post(
            "/api/spechatch/v1/projects/acme/roadmap/bulk",
            headers=dev_headers,
            json=batch,
        )
        assert r_create.status_code == 200
        assert r_create.json() == {
            "project_slug": "acme",
            "total": 2,
            "created": 2,
            "updated": 0,
            "unchanged": 0,
        }

        # Verify counter advanced past 000011 -> next allocation is 000012
        r_after = client.post(
            "/api/spechatch/v1/projects/acme/ids",
            headers={**dev_headers, "Idempotency-Key": "after-bulk"},
            json={"counter_name": "global", "prefix": "", "start": 1, "pad": 6, "step": 1},
        )
        assert r_after.status_code == 201
        assert r_after.json()["id"] == "000012"

        rows_before = {
            r["spec_id"]: r
            for r in client.get(
                "/api/spechatch/v1/projects/acme/roadmap", headers=dev_headers
            ).json()
        }
        assert rows_before["000010"]["title"] == "Final Title"
        assert rows_before["000011"]["status"] == "wont_fix"
        assert rows_before["000011"]["closed_reason"] == "Out of scope for core CLI."
        ctx_body = client.get("/api/spechatch/v1/projects/acme/context", headers=dev_headers).json()
        assert all(s["spec_id"] != "000011" for s in ctx_body["active_specs"])
        ts_10_before = rows_before["000010"]["updated_at"]

        # AC-2: Re-submitting identical batch skips all rows and preserves updated_at
        r_repeat = client.post(
            "/api/spechatch/v1/projects/acme/roadmap/bulk",
            headers=dev_headers,
            json=batch,
        )
        assert r_repeat.status_code == 200
        assert r_repeat.json() == {
            "project_slug": "acme",
            "total": 2,
            "created": 0,
            "updated": 0,
            "unchanged": 2,
        }
        rows_repeat = {
            r["spec_id"]: r
            for r in client.get(
                "/api/spechatch/v1/projects/acme/roadmap", headers=dev_headers
            ).json()
        }
        assert rows_repeat["000010"]["updated_at"] == ts_10_before

        # Partial update: 1 updated, 1 unchanged
        r_partial = client.post(
            "/api/spechatch/v1/projects/acme/roadmap/bulk",
            headers=dev_headers,
            json={
                "specs": [
                    {
                        "spec_id": "000010",
                        "kind": "spec",
                        "title": "Final Title",
                        "status": "done",
                        "version": "0.10.0",
                    },
                    {
                        "spec_id": "000011",
                        "kind": "spec",
                        "title": "Second Spec",
                        "status": "done",
                        "depends_on": ["000010"],
                        "version": "0.11.0",
                    },
                ]
            },
        )
        assert r_partial.status_code == 200
        assert r_partial.json() == {
            "project_slug": "acme",
            "total": 2,
            "created": 0,
            "updated": 1,
            "unchanged": 1,
        }

        # AC-3: Dependency cycle is rejected atomically with 400 and writes nothing
        r_cycle = client.post(
            "/api/spechatch/v1/projects/acme/roadmap/bulk",
            headers=dev_headers,
            json={
                "specs": [
                    {
                        "spec_id": "000013",
                        "kind": "spec",
                        "title": "Should Not Persist",
                        "status": "draft",
                    },
                    {
                        "spec_id": "000010",
                        "kind": "spec",
                        "title": "Cycle Trigger",
                        "status": "done",
                        "depends_on": ["000011"],
                    },
                ]
            },
        )
        assert r_cycle.status_code == 400
        assert "cycle" in r_cycle.json()["detail"].lower()
        rows_after_cycle = {
            r["spec_id"]: r
            for r in client.get(
                "/api/spechatch/v1/projects/acme/roadmap", headers=dev_headers
            ).json()
        }
        assert "000013" not in rows_after_cycle

    clear_engine_cache()
    get_settings.cache_clear()
