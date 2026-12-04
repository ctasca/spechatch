---
id: BUG-0008
kind: bugfix
title: Print interactive stdio hint and handle Ctrl+C cleanly in spechatch mcp
status: done
version: 0.53.1
authors:
- ctasca
created: '2026-12-04 09:43'
updated: '2026-12-04 09:51'
files:
  - src/spechatch/mcp_server.py
tests:
  required: true
  files:
    - tests/test_mcp_server.py
---

# BUG-0008 — Print interactive stdio hint and handle Ctrl+C cleanly in `spechatch mcp`

## 1. Bug Summary

Running `spechatch mcp` interactively in a terminal appears to hang silently (because MCP `stdio` waits on `stdin` for JSON-RPC frames), and pressing `Ctrl+C` dumps an unhandled `KeyboardInterrupt` traceback from `anyio`/`asyncio`.

## 2. Root Cause & Fix

- **Root Cause:**
  1. `run_mcp_server()` in `src/spechatch/mcp_server.py` invokes `mcp.run(transport=transport)` without notifying interactive TTY users on `stderr` and without catching `KeyboardInterrupt`.
  2. In `stdio` mode, `mcp` / `anyio` blocks a background worker thread on `sys.stdin` reads. A single `Ctrl+C` leaves `anyio` and Python's `threading._shutdown()` waiting on that blocked reader thread, forcing the user to press `Ctrl+C` 3 times and still dumping a `threading._shutdown` traceback.
- **Fix:**
  1. When `transport == "stdio"` and `sys.stdin` is an interactive TTY (`sys.stdin.isatty()`), print a concise 2-line startup hint to **`stderr`** (never `stdout`, keeping JSON-RPC framing intact for piped MCP clients).
  2. Install a `SIGINT` handler on the main thread for `stdio` mode that prints `\nspechatch MCP server stopped.` to `stderr` (when TTY), flushes `stderr`, and exits immediately with `os._exit(0)` so a single `Ctrl+C` terminates without hanging in `threading._shutdown()`, restoring the previous handler in `finally:`.
  3. Keep `except KeyboardInterrupt:` around `mcp.run(...)` as a fallback for non-main threads or HTTP transport.

### Out of Scope
- Changing MCP JSON-RPC protocol behavior or non-TTY stdio output.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** an interactive TTY `stdin` (`isatty() == True`), **WHEN** `run_mcp_server(..., transport="stdio")` runs, **THEN** it prints a helpful status/config tip to `stderr` and writes nothing to `stdout`.
- [x] **AC-2:** **GIVEN** a non-TTY piped `stdin` (`isatty() == False`), **WHEN** `run_mcp_server(..., transport="stdio")` runs, **THEN** it writes nothing to `stderr` or `stdout` before delegating to `mcp.run(...)`.
- [x] **AC-3:** **GIVEN** `mcp.run(...)` raises `KeyboardInterrupt`, **WHEN** `spechatch mcp` exits, **THEN** it suppresses the traceback and returns exit code `0`.
- [x] **AC-4:** **GIVEN** `spechatch mcp` running in `stdio` mode on the main thread, **WHEN** a single `SIGINT` (`Ctrl+C`) is received, **THEN** it prints a clean shutdown message to `stderr` (when TTY) and exits immediately with status `0` via `os._exit(0)` without hanging on blocked `stdin` worker threads or printing a `threading._shutdown` traceback.
