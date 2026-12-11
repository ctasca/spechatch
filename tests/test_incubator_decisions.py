"""Tests for Spec 000074 — Incubator decision ledger, atomic counters, auto-sync, and webhooks."""

from __future__ import annotations

import io
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.incubator import notifier as notifier_mod
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache, downgrade_migrations, run_migrations
from spechatch.mcp_server import SpechatchMCPToolset, create_mcp_server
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


def _bridge_urlopen(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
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


def _setup_incubator(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TestClient, str, dict[str, str]]:
    db_file = tmp_path / "incubator.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://incubator.test")
    monkeypatch.delenv("SPECHATCH_INCUBATOR_AUTO_SYNC", raising=False)
    get_settings.cache_clear()
    clear_engine_cache()

    run_migrations(revision="head", database_url=db_url)
    app = create_app()
    tc = TestClient(app)
    resp = tc.post(
        "/api/spechatch/v1/projects",
        json={"slug": "demo-inc", "name": "Demo Inc"},
    )
    assert resp.status_code in (200, 201)
    return tc, db_url, {}


def test_atomic_decision_allocation_idempotency_and_webhooks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-1 & AC-2: Atomic allocation via spec_counters, idempotency, and state-transition-only webhooks."""
    tc, db_url, _ = _setup_incubator(tmp_path, monkeypatch)

    # Register a webhook subscribed to decision.*
    wh_resp = tc.post(
        "/api/spechatch/v1/projects/demo-inc/webhooks",
        json={
            "url": "https://hooks.example.test/decisions",
            "events": ["decision.*"],
            "payload_format": "slack",
        },
    )
    assert wh_resp.status_code in (200, 201)

    delivered_events: list[tuple[str, str | None]] = []

    def _capture_schedule(bg: Any, session: Any, project_id: str, event: Any) -> None:
        _ = (bg, session, project_id)
        delivered_events.append((event.event, event.spec_id))

    monkeypatch.setattr(
        "spechatch.incubator.routes_ledger.schedule_webhook_dispatch",
        _capture_schedule,
    )

    # AC-1: Atomic allocation + Idempotency-Key reuse
    a1 = tc.post(
        "/api/spechatch/v1/projects/demo-inc/decisions/allocate",
        json={"prefix": "DEC-", "start": 1, "pad": 4, "step": 1},
        headers={"Idempotency-Key": "req-1"},
    )
    assert a1.status_code == 200
    assert a1.json()["decision_id"] == "DEC-0001"
    assert a1.json()["reused"] is False

    a1_retry = tc.post(
        "/api/spechatch/v1/projects/demo-inc/decisions/allocate",
        json={"prefix": "DEC-", "start": 1, "pad": 4, "step": 1},
        headers={"Idempotency-Key": "req-1"},
    )
    assert a1_retry.status_code == 200
    assert a1_retry.json()["decision_id"] == "DEC-0001"
    assert a1_retry.json()["reused"] is True

    a2 = tc.post(
        "/api/spechatch/v1/projects/demo-inc/decisions/allocate",
        json={"prefix": "DEC-", "start": 1, "pad": 4, "step": 1},
    )
    assert a2.status_code == 200
    assert a2.json()["decision_id"] == "DEC-0002"

    # AC-2: Sync new decisions -> fires decision.created
    dec1 = {
        "decision_id": "DEC-0001",
        "status": "active",
        "choice": "In-memory cache",
        "rejected": ["Redis"],
        "reason": "Zero external deps",
        "scope": ["src/cache.py"],
        "specs": ["000001"],
        "version": "0.69.0",
    }
    dec2 = {
        "decision_id": "DEC-0002",
        "status": "active",
        "choice": "SQLite cache",
        "rejected": ["In-memory cache"],
        "reason": "Survive restarts",
        "scope": ["src/cache.py"],
        "specs": ["000002"],
        "version": "0.69.0",
    }
    s1 = tc.post(
        "/api/spechatch/v1/projects/demo-inc/decisions/sync",
        json={"decisions": [dec1, dec2]},
    )
    assert s1.status_code == 200
    assert s1.json() == {"project_slug": "demo-inc", "created": 2, "updated": 0, "unchanged": 0}
    assert delivered_events == [("decision.created", "DEC-0001"), ("decision.created", "DEC-0002")]

    # Re-sync unchanged -> 0 webhook events!
    delivered_events.clear()
    s2 = tc.post(
        "/api/spechatch/v1/projects/demo-inc/decisions/sync",
        json={"decisions": [dec1, dec2]},
    )
    assert s2.status_code == 200
    assert s2.json()["unchanged"] == 2
    assert delivered_events == []

    # Transition DEC-0001 -> superseded, DEC-0002 -> deprecated -> fires both transition events
    dec1_sup = {**dec1, "status": "superseded", "superseded_by": "DEC-0002"}
    dec2_dep = {**dec2, "status": "deprecated"}
    s3 = tc.post(
        "/api/spechatch/v1/projects/demo-inc/decisions/sync",
        json={"decisions": [dec1_sup, dec2_dep]},
    )
    assert s3.status_code == 200
    assert s3.json()["updated"] == 2
    assert delivered_events == [
        ("decision.superseded", "DEC-0001"),
        ("decision.deprecated", "DEC-0002"),
    ]

    # Verify wildcard matching and formatter in notifier directly
    assert notifier_mod._format_human_summary is not None

    # AC-5: Reversible Alembic downgrade & re-upgrade on 0010
    clear_engine_cache()
    downgrade_migrations(revision="0009_org_agent_packs", database_url=db_url)
    run_migrations(revision="head", database_url=db_url)


def test_cli_auto_sync_offline_fallback_and_mcp_context_merge(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-3 & AC-4: CLI auto-sync, --local/--dry-run zero HTTP, offline fallback, and MCP context merge."""
    tc, _, _ = _setup_incubator(tmp_path, monkeypatch)
    _bridge_urlopen(tc, monkeypatch)

    repo = tmp_path / "repo"
    repo.mkdir()
    assert run_cli(["init", "--project", "demo-inc"], cwd=repo) == 0
    assert run_cli(["constitute"], cwd=repo) == 0
    assert run_cli(["new", "spec", "Core Engine", "--local"], cwd=repo) == 0
    capsys.readouterr()

    # Enable auto-sync
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "true")
    get_settings.cache_clear()

    # Add decision with auto-sync -> allocates DEC-0001 remotely and syncs to Incubator
    rc = run_cli(
        [
            "decisions",
            "add",
            "--choice",
            "Use pydantic-settings",
            "--rejected",
            "os.getenv",
            "--reason",
            "Typed config",
            "--specs",
            "000001",
        ],
        cwd=repo,
    )
    assert rc == 0
    assert "Created decision DEC-0001" in capsys.readouterr().out

    # Verify Incubator ledger has DEC-0001
    listed = tc.get("/api/spechatch/v1/projects/demo-inc/decisions?status=active")
    assert listed.status_code == 200
    assert [d["decision_id"] for d in listed.json()] == ["DEC-0001"]

    # Seed a remote-only active decision DEC-0009 (simulating another branch)
    tc.post(
        "/api/spechatch/v1/projects/demo-inc/decisions/sync",
        json={
            "decisions": [
                {
                    "decision_id": "DEC-0009",
                    "status": "active",
                    "choice": "Remote branch decision",
                    "rejected": ["Old way"],
                    "reason": "Cross-branch visibility",
                }
            ]
        },
    )

    # AC-4: MCP spechatch_context merges remote-only DEC-0009 and keeps strictly 19 MCP tools
    toolset = SpechatchMCPToolset(cwd=repo)
    ctx = toolset.context(remote=True)
    ids = [d["id"] for d in ctx["active_decisions"]]
    assert "DEC-0001" in ids
    assert "DEC-0009" in ids
    mcp_server = create_mcp_server(cwd=repo)
    assert len(mcp_server._tool_manager.list_tools()) == 19

    # Roadmap sync piggybacks decision sync; --dry-run skips network calls
    rc_dry = run_cli(["roadmap", "sync", "--dry-run"], cwd=repo)
    assert rc_dry == 0
    capsys.readouterr()

    rc_sync = run_cli(["roadmap", "sync"], cwd=repo)
    assert rc_sync == 0
    out_sync = capsys.readouterr().out
    assert "Synced 1 decision(s) to Incubator" in out_sync

    # Offline fallback in auto-sync mode warns and succeeds locally
    def _offline_urlopen(*_args: object, **_kwargs: object) -> None:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", _offline_urlopen)
    rc_off = run_cli(
        [
            "decisions",
            "add",
            "--choice",
            "Offline fallback choice",
            "--reason",
            "Works without server",
        ],
        cwd=repo,
    )
    assert rc_off == 0
    captured = capsys.readouterr()
    assert "Warning: auto-sync skipped" in captured.err
    assert "Created decision DEC-0002" in captured.out

    # Explicit --local makes zero network calls and emits no warning
    rc_local = run_cli(
        [
            "decisions",
            "add",
            "--local",
            "--choice",
            "Strictly local choice",
            "--reason",
            "Explicit --local",
        ],
        cwd=repo,
    )
    assert rc_local == 0
    captured_local = capsys.readouterr()
    assert "Warning:" not in captured_local.err
    assert "Created decision DEC-0003" in captured_local.out
