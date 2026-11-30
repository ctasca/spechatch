---
id: '000021'
kind: spec
title: MCP Incubator Auto-Sync Setting (SPECHATCH_INCUBATOR_AUTO_SYNC)
status: done
version: 0.21.0
authors:
- ctasca
created: '2026-11-30 11:56'
updated: '2026-11-30 12:07'
files:
  - src/spechatch/settings.py
  - src/spechatch/mcp_server.py
  - src/spechatch/manpage.py
  - .env.example
  - README.md
tests:
  required: true
  files:
    - tests/test_mcp_auto_sync.py
    - tests/test_readme_docs.py
---

# 000021 — MCP Incubator Auto-Sync Setting (`SPECHATCH_INCUBATOR_AUTO_SYNC`)

## 1. Intent & Problem

When AI coding agents invoke `spechatch` MCP tools (`spechatch_new_spec`, `spechatch_roadmap_sync`, `spechatch_step`, `spechatch_context`), `remote` currently defaults to `False`. Developers running an active Incubator server must remember to instruct the agent to pass `remote=True` every time, or manually run `spechatch roadmap sync --remote` afterward.

This specification adds a typed `SPECHATCH_INCUBATOR_AUTO_SYNC` boolean setting (`incubator_auto_sync: bool = False`) to `SpechatchSettings` so teams can opt into automatic Incubator syncing from MCP tools while keeping local-only overrides and graceful offline fallback when the Incubator is unreachable.

## 2. Scope & Non-Goals

### In Scope
- Add `incubator_auto_sync: bool = False` to `SpechatchSettings` and `_OptionalSettingsFields` in `src/spechatch/settings.py` (supports `SPECHATCH_INCUBATOR_AUTO_SYNC` and project-prefixed `SPECHATCH_<SECRET_PREFIX>_INCUBATOR_AUTO_SYNC` with standard layer precedence).
- Update `SpechatchMCPToolset` and FastMCP tool signatures in `src/spechatch/mcp_server.py` so `remote: bool | None = None` on:
  - `spechatch_context(spec_id=None, remote=None)`
  - `spechatch_new_spec(..., remote=None)`
  - `spechatch_step(spec_id, remote=None)`
  - `spechatch_roadmap_sync(dry_run=False, remote=None, locale=None)`
- Resolution & failure semantics:
  - Explicit `remote=True`: always performs strict remote sync (returns `{"error": ...}` if Incubator is unreachable).
  - Explicit `remote=False`: stays strictly local even when `SPECHATCH_INCUBATOR_AUTO_SYNC=true`.
  - Omitted `remote=None` with `SPECHATCH_INCUBATOR_AUTO_SYNC=true`: automatically syncs to the Incubator; if the Incubator is unreachable or degraded, falls back gracefully to local execution and attaches a non-fatal `"warning"` (never blocking local SDD work).
  - `offline=True` on `spechatch_new_spec` always stays offline (`DRAFT-*`) regardless of `SPECHATCH_INCUBATOR_AUTO_SYNC`.
- Document `SPECHATCH_INCUBATOR_AUTO_SYNC` in `src/spechatch/manpage.py`, `.env.example`, and `README.md`.
- Add unit and integration tests in `tests/test_mcp_auto_sync.py`.

### Out of Scope
- Changing CLI default behavior (`spechatch new`, `spechatch roadmap sync`, `spechatch step` keep explicit `--remote` flag).
- Background file-watching daemons.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `SPECHATCH_INCUBATOR_AUTO_SYNC` (or `SPECHATCH_<PREFIX>_INCUBATOR_AUTO_SYNC`) is set via env or `.env` files, THE SYSTEM SHALL load it via `SpechatchSettings` defaulting to `False` when unset.
- [x] **AC-2:** WHEN `SPECHATCH_INCUBATOR_AUTO_SYNC=true` and an MCP caller invokes `spechatch_new_spec`, `spechatch_roadmap_sync`, `spechatch_step`, or `spechatch_context` with `remote=None` against a reachable Incubator, THE SYSTEM SHALL automatically sync with the Incubator (allocating remote IDs / upserting roadmap / fetching remote context).
- [x] **AC-3:** WHEN `SPECHATCH_INCUBATOR_AUTO_SYNC=true` and an MCP caller explicitly passes `remote=False` (or `offline=True` on `spechatch_new_spec`), THE SYSTEM SHALL execute locally without calling the Incubator.
- [x] **AC-4:** WHEN `SPECHATCH_INCUBATOR_AUTO_SYNC=true` and an MCP caller invokes a tool with `remote=None` while the Incubator is unreachable, THE SYSTEM SHALL succeed locally and include a descriptive non-fatal `"warning"` in the response payload (whereas explicit `remote=True` SHALL still return `{"error": ...}`).
- [x] **AC-5:** WHEN the automated test suite runs, THE SYSTEM SHALL verify `SPECHATCH_INCUBATOR_AUTO_SYNC` is documented in `.env.example`, `README.md`, and `spechatch man --raw`.

## 4. Edge Cases, Empty States & Error Handling

- **Explicit `remote=True` vs implicit auto-sync:** Explicit `remote=True` keeps strict error behavior (`{"error": ...}`) so callers that require atomic remote IDs fail fast; implicit auto-sync (`remote=None` + `SPECHATCH_INCUBATOR_AUTO_SYNC=true`) warns and falls back to local execution when the server/container is stopped.
- **`dry_run=True` on `spechatch_roadmap_sync`:** Even with auto-sync enabled, `dry_run=True` never writes files or sends remote upserts (only reports `would_upsert`).

## 5. Clarifications / Open Questions

- None — builds directly on `SpechatchSettings` and `000020` health/reachability semantics.
