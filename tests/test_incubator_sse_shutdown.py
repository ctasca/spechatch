"""Regression tests for BUG-0017: Graceful CTRL+C shutdown with active SSE connections."""

from __future__ import annotations

import argparse
import asyncio
import inspect
import signal
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from spechatch.cli import _build_incubator_server, _cmd_serve
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache, get_db_engine
from spechatch.incubator.events import ProjectEventBus, get_event_bus
from spechatch.incubator.routes_coordination import stream_events
from spechatch.settings import get_settings


def _setup_incubator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "incubator_sse_shutdown.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()
    app = create_app(run_startup=True)
    return TestClient(app)


def test_event_bus_close_all_wakes_subscribers_and_reopen_resets() -> None:
    """AC-1: close_all() delivers None sentinel to active queues and reopen() resets state."""

    async def _exercise() -> None:
        bus = ProjectEventBus()
        q1 = bus.subscribe("proj-a")
        q2 = bus.subscribe("proj-b")
        assert bus.is_shutting_down is False

        bus.close_all()
        assert bus.is_shutting_down is True

        # Both queues immediately receive the None shutdown sentinel
        assert await asyncio.wait_for(q1.get(), timeout=1.0) is None
        assert await asyncio.wait_for(q2.get(), timeout=1.0) is None

        # A late subscriber arriving during shutdown also receives None immediately
        q_late = bus.subscribe("proj-a")
        assert await asyncio.wait_for(q_late.get(), timeout=1.0) is None

        # reopen() restores normal operation for subsequent connections
        bus.reopen()
        assert bus.is_shutting_down is False
        q3 = bus.subscribe("proj-a")
        bus.publish(event="roadmap.upserted", project_slug="proj-a")
        ev = await asyncio.wait_for(q3.get(), timeout=1.0)
        assert ev is not None
        assert ev.event == "roadmap.upserted"
        bus.unsubscribe("proj-a", q3)

    asyncio.run(_exercise())


def test_sse_stream_closes_cleanly_on_event_bus_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-2: Active /events SSE stream closes promptly without hanging when close_all() runs."""
    with _setup_incubator(tmp_path, monkeypatch) as client:
        # Ensure project exists
        resp = client.post(
            "/api/spechatch/v1/projects",
            json={"slug": "sse-proj", "name": "SSE Project"},
        )
        assert resp.status_code in (200, 201)

        def _wait_for_subscriber(slug: str, timeout: float = 5.0) -> bool:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if get_event_bus()._subscribers.get(slug):
                    return True
                time.sleep(0.01)
            return False

        def _trigger_shutdown() -> None:
            _wait_for_subscriber("sse-proj")
            get_event_bus().close_all()

        t = threading.Thread(target=_trigger_shutdown, daemon=True)
        t.start()

        started = time.monotonic()
        with client.stream(
            "GET", "/api/spechatch/v1/projects/sse-proj/events?replay=0"
        ) as stream_resp:
            assert stream_resp.status_code == 200
            chunks = list(stream_resp.iter_lines())
        elapsed = time.monotonic() - started
        t.join(timeout=2.0)

        assert elapsed < 3.0, f"SSE stream hung on shutdown ({elapsed:.2f}s)"
        assert chunks == []
        assert get_event_bus().is_shutting_down is True
        # Subscriber queue must be cleaned up on exit
        assert get_event_bus()._subscribers.get("sse-proj", []) == []

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()


def test_incubator_server_handle_exit_closes_sse_and_deduplicates_sigint() -> None:
    """AC-3: _IncubatorServer.handle_exit closes event bus, sets should_exit, and bounds timeout."""
    bus = get_event_bus()
    bus.clear()
    try:
        server = _build_incubator_server(
            host="127.0.0.1",
            port=8787,
            timeout_graceful_shutdown=2,
        )
        assert server.config.timeout_graceful_shutdown == 2
        assert bus.is_shutting_down is False

        server.handle_exit(signal.SIGINT, None)
        assert bus.is_shutting_down is True
        assert server.should_exit is True
        assert server._captured_signals.count(signal.SIGINT) == 1

        # Second SIGINT should deduplicate _captured_signals while still setting force_exit
        server.handle_exit(signal.SIGINT, None)
        assert server.force_exit is True
        assert server._captured_signals.count(signal.SIGINT) == 1
    finally:
        bus.clear()


def test_cmd_serve_returns_zero_on_keyboard_interrupt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-4: _cmd_serve catches KeyboardInterrupt after SIGINT and returns 0 cleanly."""
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    get_settings.cache_clear()

    class _FakeServer:
        def run(self) -> None:
            raise KeyboardInterrupt

    def _fake_builder(*, host: str, port: int, timeout_graceful_shutdown: int = 2) -> Any:
        assert host == "127.0.0.1"
        assert port == 8787
        assert timeout_graceful_shutdown == 2
        return _FakeServer()

    monkeypatch.setattr("spechatch.cli._build_incubator_server", _fake_builder)

    args = argparse.Namespace(
        host="127.0.0.1",
        port=8787,
        reload=False,
        auth=False,
        allow_insecure_open_mode=False,
    )
    try:
        assert _cmd_serve(args) == 0
    finally:
        get_settings.cache_clear()


def test_sse_stream_releases_db_connection_before_streaming(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BUG-0018 (AC-1, AC-2): /events must not hold a DB session/connection while streaming."""
    # AC-1: stream_events must not accept a FastAPI SessionDep generator dependency
    assert "session" not in inspect.signature(stream_events).parameters

    with _setup_incubator(tmp_path, monkeypatch) as client:
        resp = client.post(
            "/api/spechatch/v1/projects",
            json={"slug": "sse-pool-proj", "name": "SSE Pool Project"},
        )
        assert resp.status_code in (200, 201)

        engine = get_db_engine()
        active_checkouts = 0
        checkins_before_event: list[int] = []

        @event.listens_for(engine, "checkout")
        def _on_checkout(_dbapi_conn: Any, _conn_record: Any, _conn_proxy: Any) -> None:
            nonlocal active_checkouts
            active_checkouts += 1

        @event.listens_for(engine, "checkin")
        def _on_checkin(_dbapi_conn: Any, _conn_record: Any) -> None:
            nonlocal active_checkouts
            active_checkouts -= 1

        def _publish_and_record() -> None:
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if get_event_bus()._subscribers.get("sse-pool-proj"):
                    break
                time.sleep(0.01)
            # While the SSE stream is open, zero DB connections may remain checked out
            checkins_before_event.append(active_checkouts)
            if get_event_bus()._subscribers.get("sse-pool-proj"):
                get_event_bus().publish(event="spec.status_changed", project_slug="sse-pool-proj")
            else:
                get_event_bus().close_all()

        t = threading.Thread(target=_publish_and_record, daemon=True)
        t.start()

        with client.stream(
            "GET",
            "/api/spechatch/v1/projects/sse-pool-proj/events?replay=0&max_events=1",
        ) as stream_resp:
            assert stream_resp.status_code == 200
            lines = [line for line in stream_resp.iter_lines() if line]
        t.join(timeout=2.0)

        assert checkins_before_event == [0], (
            f"Expected 0 checked-out DB connections while SSE stream is open, got {checkins_before_event}"
        )
        assert active_checkouts == 0
        assert any("event: spec.status_changed" in line for line in lines)

        # AC-2: Unknown project still returns 404 cleanly
        missing = client.get("/api/spechatch/v1/projects/no-such-project/events?replay=0")
        assert missing.status_code == 404
        assert active_checkouts == 0

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()
