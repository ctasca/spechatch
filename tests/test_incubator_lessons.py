"""E-0010 / 000134: Incubator Lessons Learned ledger, REST API, Board data, SSE, and migration tests."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.client import IncubatorClient
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.incubator.app import create_app
from spechatch.incubator.database import (
    clear_engine_cache,
    downgrade_migrations,
    run_migrations,
)
from spechatch.incubator.events import get_event_bus
from spechatch.lessons import create_lesson
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.settings import get_settings


@pytest.fixture()
def incubator_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    db_file = tmp_path / "incubator_lessons.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "SuperSecret123!")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", "shk_test_admin_key_lessons_000134")
    get_settings.cache_clear()
    clear_engine_cache()
    run_migrations("head", database_url=db_url)
    # Also exercise downgrade -> upgrade round-trip for 0014_lessons_ledger
    downgrade_migrations("0013_board_sessions", database_url=db_url)
    run_migrations("head", database_url=db_url)
    app = create_app()
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()
    clear_engine_cache()


def _auth(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def test_incubator_lessons_rbac_sync_upsert_board_context_and_sse(
    incubator_client: TestClient,
) -> None:
    """000134 (AC-1, AC-2): RBAC, REST sync/upsert/list, /context, /board/data, and post-commit SSE."""
    admin_hdr = _auth("shk_test_admin_key_lessons_000134")

    # Create project
    r = incubator_client.post(
        "/api/spechatch/v1/projects",
        headers=admin_hdr,
        json={"slug": "demo", "name": "Demo"},
    )
    assert r.status_code == 201

    # Create viewer user & API key
    r_u = incubator_client.post(
        "/api/spechatch/v1/users",
        headers=admin_hdr,
        json={
            "username": "viewer1",
            "password": "ViewerPassword123!",
            "full_name": "Viewer One",
            "role": "member",
            "actor_type": "human",
        },
    )
    assert r_u.status_code in (200, 201), r_u.text
    user_id = r_u.json()["id"]
    r_m = incubator_client.post(
        "/api/spechatch/v1/projects/demo/members",
        headers=admin_hdr,
        json={"user_id": user_id, "role": "viewer"},
    )
    assert r_m.status_code in (200, 201), r_m.text
    r_k = incubator_client.post(
        f"/api/spechatch/v1/users/{user_id}/api-keys",
        headers=admin_hdr,
        json={"name": "viewer-key"},
    )
    assert r_k.status_code in (200, 201), r_k.text
    viewer_hdr = _auth(r_k.json()["api_key"])

    # Viewer cannot write lessons
    r_forbid = incubator_client.post(
        "/api/spechatch/v1/projects/demo/lessons/sync",
        headers=viewer_hdr,
        json={"lessons": [{"lesson_id": "LL-0001", "title": "No write"}]},
    )
    assert r_forbid.status_code == 403

    # Capture post-commit SSE events published to the event bus
    published_events: list[str] = []
    bus = get_event_bus()
    orig_publish = bus.publish

    def _spy_publish(*args: object, **kwargs: object) -> object:
        ev_name = kwargs.get("event") if "event" in kwargs else (args[0] if args else "")
        published_events.append(str(ev_name))
        return orig_publish(*args, **kwargs)  # type: ignore[arg-type]

    bus.publish = _spy_publish  # type: ignore[method-assign]
    try:
        # Developer/admin bulk sync
        r_sync = incubator_client.post(
            "/api/spechatch/v1/projects/demo/lessons/sync",
            headers=admin_hdr,
            json={
                "lessons": [
                    {
                        "lesson_id": "LL-0001",
                        "title": "MySQL utf8mb4 unique index length",
                        "status": "active",
                        "severity": "high",
                        "source_spec": "000127",
                        "scope": ["src/spechatch/incubator/**"],
                        "tags": ["mysql", "migrations"],
                        "error_signature": "Specified key was too long",
                        "file_path": "specs/lessons/LL-0001-mysql.md",
                        "org_wide": False,
                    }
                ]
            },
        )
        assert r_sync.status_code == 200
        assert r_sync.json()["created"] == 1

        # Single PUT upsert
        r_put = incubator_client.put(
            "/api/spechatch/v1/projects/demo/lessons/LL-0002",
            headers=admin_hdr,
            json={
                "lesson_id": "LL-0002",
                "title": "Publish SSE after DB commit",
                "status": "active",
                "severity": "critical",
                "source_spec": "HF-0027",
                "scope": ["src/spechatch/incubator/routes_coordination.py"],
                "tags": ["sse"],
                "file_path": "specs/lessons/LL-0002-sse.md",
            },
        )
        assert r_put.status_code == 200
        assert r_put.json()["lesson_id"] == "LL-0002"
        assert r_put.json()["org_wide"] is False

        assert "lesson.synced" in published_events
        assert "lesson.updated" in published_events
    finally:
        bus.publish = orig_publish  # type: ignore[method-assign]

    # Viewer can list lessons with filters
    r_list = incubator_client.get(
        "/api/spechatch/v1/projects/demo/lessons?status=active&severity=critical&tag=sse",
        headers=viewer_hdr,
    )
    assert r_list.status_code == 200
    assert [row["lesson_id"] for row in r_list.json()] == ["LL-0002"]

    # /context includes active_lessons
    r_ctx = incubator_client.get("/api/spechatch/v1/projects/demo/context", headers=viewer_hdr)
    assert r_ctx.status_code == 200
    assert {item["lesson_id"] for item in r_ctx.json()["active_lessons"]} == {"LL-0001", "LL-0002"}

    # /board/data includes lessons for Live Spec Board Lessons tab
    r_ticket = incubator_client.post(
        "/api/spechatch/v1/projects/demo/board/session", headers=viewer_hdr
    )
    assert r_ticket.status_code == 200, r_ticket.text
    redeem_url = r_ticket.json()["launch_url"]
    r_board = incubator_client.get(redeem_url, follow_redirects=False)
    assert r_board.status_code in (302, 303, 307), r_board.text
    incubator_client.cookies.update(r_board.cookies)
    try:
        r_data = incubator_client.get("/api/spechatch/v1/projects/demo/board/data")
    finally:
        incubator_client.cookies.clear()
    assert r_data.status_code == 200
    board_lessons = r_data.json()["lessons"]
    assert {item["id"] for item in board_lessons} == {"LL-0001", "LL-0002"}


def test_mcp_roadmap_sync_and_context_merge_remote_lessons(tmp_path: Path) -> None:
    """000134 (AC-3): MCP roadmap_sync syncs local lessons and context merges remote active_lessons."""
    cfg = default_project_config("demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    create_lesson(
        cfg,
        tmp_path,
        title="Local lesson one",
        severity="high",
        scope=["src/**"],
    )

    synced_payloads: list[list[dict[str, object]]] = []

    class _FakeClient:
        def upsert_roadmap_bulk(
            self, project: str, *, specs: object, constitution_hash: object
        ) -> dict[str, int]:
            return {"total": 0, "created": 0, "updated": 0, "unchanged": 0}

        def sync_lessons(
            self, project: str, *, lessons: list[dict[str, object]], prune: bool = False
        ) -> dict[str, int]:
            synced_payloads.append(lessons)
            return {"created": len(lessons), "updated": 0, "unchanged": 0, "pruned": 0}

        def get_context(self, project: str, *, spec_id: str | None = None) -> dict[str, object]:
            return {
                "project_slug": project,
                "active_decisions": [],
                "active_lessons": [
                    {
                        "lesson_id": "LL-0099",
                        "title": "Remote shared lesson",
                        "severity": "critical",
                        "source_spec": "000134",
                        "scope": ["src/**"],
                        "tags": ["remote"],
                        "file_path": "specs/lessons/LL-0099-remote.md",
                    }
                ],
            }

    svc = SpechatchMCPToolset(cwd=tmp_path)
    svc._client = lambda _cfg: _FakeClient()  # type: ignore[method-assign,assignment,return-value]

    rm_res = svc.roadmap_sync(remote=True)
    assert rm_res["lessons_synced"]["created"] == 1
    assert synced_payloads and synced_payloads[0][0]["lesson_id"] == "LL-0001"

    ctx_res = svc.context(remote=True)
    lesson_ids = {item["id"] for item in ctx_res["active_lessons"]}
    assert {"LL-0001", "LL-0099"}.issubset(lesson_ids)
    # Also verify IncubatorClient exposes all 3 lesson methods
    assert hasattr(IncubatorClient, "sync_lessons")
    assert hasattr(IncubatorClient, "upsert_lesson")
    assert hasattr(IncubatorClient, "list_lessons")
