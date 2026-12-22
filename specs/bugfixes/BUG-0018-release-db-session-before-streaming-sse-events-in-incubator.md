---
id: BUG-0018
kind: bugfix
title: Release DB Session Before Streaming SSE Events in Incubator
status: done
version: 0.114.1
created: 2026-12-22 14:53
updated: '2026-12-22 14:57'
tests:
  required: true
  files:
  - tests/test_incubator_sse_shutdown.py
---

# BUG-0018 — Release DB Session Before Streaming SSE Events in Incubator

## 1. Bug Summary & Reproduction Steps

1. Run the Incubator server backed by PostgreSQL / Neon (`postgresql+psycopg://...`).
2. Open the Live Spec Board (`spechatch board`), which establishes a long-lived `EventSource` SSE connection to `GET /api/spechatch/v1/projects/{slug}/events?replay=0`.
3. Leave the board open across idle compute suspension / connection reset or disconnect/reload the tab (or shut down Incubator).
4. Observe `sqlalchemy.exc.InternalError: (psycopg.InternalError) received 2 results from command 'ROLLBACK'` during FastAPI's teardown of `get_session()`.

## 2. Root Cause

In `src/spechatch/incubator/routes_coordination.py`, `stream_events` (`GET /events`) declares `session: SessionDep` (`Depends(get_session)`). FastAPI keeps generator dependencies open until the returned `StreamingResponse` finishes streaming. Because `resolve_board_read_project(request, session, slug)` executes a `SELECT` on that session at connection startup, a PostgreSQL/`psycopg` connection remains checked out from SQLAlchemy's pool in an open transaction for the entire lifetime of the SSE stream (minutes or hours).

When the connection is later dropped/reset by Neon/PostgreSQL or cancelled on client disconnect, SQLAlchemy's session exit issues `ROLLBACK` on a desynchronized `psycopg` connection, raising `psycopg.InternalError: received 2 results from command 'ROLLBACK'`. In addition, holding one DB connection per active SSE tab risks exhausting the SQLAlchemy connection pool.

## 3. Proposed Fix

Remove `session: SessionDep` from `stream_events` in `src/spechatch/incubator/routes_coordination.py` and resolve `project_slug` inside a short-lived `with Session(get_db_engine()) as session:` context manager **before** constructing and returning `StreamingResponse`. This guarantees the DB connection is cleanly closed and returned to the pool immediately after auth/project resolution, holding zero DB connections while streaming SSE events.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** the `stream_events` (`GET /api/spechatch/v1/projects/{slug}/events`) endpoint in `src/spechatch/incubator/routes_coordination.py`, **WHEN** inspecting its FastAPI dependencies and opening an active SSE stream, **THEN** `stream_events` does not hold a `SessionDep` across the `StreamingResponse` lifetime and zero SQLAlchemy engine connections remain checked out while the SSE stream is open and delivering events.
- [x] **AC-2:** **GIVEN** an Incubator server with authentication enabled or disabled and a valid project, **WHEN** a client connects to `GET /api/spechatch/v1/projects/{slug}/events`, receives live events, and disconnects or triggers `EventBus.close_all()`, **THEN** authentication/project resolution still succeeds (and unauthorized/unknown-project requests still return `401`/`404`), events stream normally, and closing the stream performs no late DB `ROLLBACK`.
