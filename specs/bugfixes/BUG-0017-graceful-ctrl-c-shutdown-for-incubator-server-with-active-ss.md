---
id: BUG-0017
kind: bugfix
title: Graceful CTRL+C shutdown for Incubator server with active SSE connections
status: done
version: '0.111.2'
created: 2026-12-22 13:16
updated: '2026-12-22 13:17'
tests:
  required: true
  files:
    - tests/test_incubator_sse_shutdown.py
---

# BUG-0017 — Graceful CTRL+C shutdown for Incubator server with active SSE connections

## 1. Bug Summary & Reproduction Steps

1. Start the Incubator server via `spechatch serve`.
2. Open the Spec Board (`spechatch board`) or any SSE client connected to `GET /api/spechatch/v1/projects/{slug}/events?replay=0`.
3. Press `CTRL+C` in the terminal running `spechatch serve`.
4. **Observed:** Uvicorn prints `Waiting for connections to close. (CTRL+C to force quit)` and hangs indefinitely because the SSE `StreamingResponse` generator never exits. Pressing `CTRL+C` a second time force-kills the server and dumps a noisy `CancelledError` / `KeyboardInterrupt` traceback from `uvicorn/server.py:capture_signals` and `httptools_impl.py:receive`.

## 2. Root Cause

1. **`_event_generator()` in `src/spechatch/incubator/routes_coordination.py`** runs an infinite `while True` loop waiting on `asyncio.wait_for(queue.get(), timeout=15.0)` and emitting `: keep-alive\n\n` forever. It neither checks `await request.is_disconnected()` nor receives a server-shutdown signal, nor catches `asyncio.CancelledError`.
2. **`ProjectEventBus` in `src/spechatch/incubator/events.py`** has no shutdown/sentinel mechanism (`close_all()`) to wake blocked subscriber queues.
3. **Uvicorn's shutdown sequence** waits for all open HTTP connections to finish (`Waiting for connections to close.`) *before* invoking FastAPI's ASGI `lifespan` shutdown hook, and `spechatch serve` (`src/spechatch/cli.py`) calls `uvicorn.run(...)` with no `timeout_graceful_shutdown`, no `handle_exit` hook to close SSE streams on `SIGINT`/`SIGTERM`, and no `KeyboardInterrupt` handler for clean exit.

## 3. Proposed Fix

1. **`src/spechatch/incubator/events.py` (`ProjectEventBus`):**
   - Support a `None` shutdown sentinel on subscriber queues (`asyncio.Queue[IncubatorEvent | None]`).
   - Add `close_all()`, `reopen()`, and `is_shutting_down` so server shutdown immediately wakes every blocked SSE subscriber queue with `None` via `loop.call_soon_threadsafe`. Reset shutdown state in `clear()` as well.
2. **`src/spechatch/incubator/routes_coordination.py` (`stream_events` / `_event_generator`):**
   - Exit immediately if `bus.is_shutting_down` or when `queue.get()` yields `None`.
   - Check `await request.is_disconnected()` on keep-alive timeout so dropped clients release their subscriber queue promptly.
   - Catch `asyncio.CancelledError` cleanly and return (still executing `finally: bus.unsubscribe(...)`).
3. **`src/spechatch/incubator/app.py` (`_lifespan`):**
   - Call `get_event_bus().reopen()` on startup and `get_event_bus().close_all()` on shutdown.
4. **`src/spechatch/cli.py` (`_cmd_serve`):**
   - When `reload=False`, run a lightweight `_IncubatorServer(uvicorn.Server)` subclass that overrides `handle_exit(sig, frame)` to call `get_event_bus().close_all()` immediately on `SIGINT`/`SIGTERM` before delegating to `super().handle_exit(sig, frame)`, waking all open SSE streams before Uvicorn waits for connections.
   - Configure `timeout_graceful_shutdown=2` on both `uvicorn.Config` and `uvicorn.run(..., reload=True)` so no lingering client can hang shutdown indefinitely.
   - Catch `KeyboardInterrupt` cleanly in `_cmd_serve` and return `0` without dumping a traceback.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** an active SSE subscriber on `ProjectEventBus`, **WHEN** `bus.close_all()` is called, **THEN** every active subscriber queue immediately receives the `None` shutdown sentinel, `bus.is_shutting_down` becomes `True`, and `bus.reopen()` resets it for subsequent connections.
- [x] **AC-2:** **GIVEN** a client streaming `GET /api/spechatch/v1/projects/{slug}/events?replay=0`, **WHEN** `get_event_bus().close_all()` is triggered while the stream is waiting for events, **THEN** the SSE response closes cleanly without hanging and unsubscribes its queue from the event bus.
- [x] **AC-3:** **GIVEN** `_IncubatorServer` created for `spechatch serve`, **WHEN** `handle_exit(signal.SIGINT, None)` is invoked, **THEN** `get_event_bus().close_all()` is called immediately and `server.should_exit` is set to `True` with `timeout_graceful_shutdown` configured on `uvicorn.Config`.
- [x] **AC-4:** **GIVEN** `spechatch serve` running in the CLI, **WHEN** Uvicorn exits via `KeyboardInterrupt` after `SIGINT`, **THEN** `_cmd_serve` exits cleanly with return code `0` and no unhandled traceback.
