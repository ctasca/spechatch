---
id: 000095
kind: spec
title: Offline Local-Disk Fallback for spechatch_epic and CLI epic Commands
status: done
version: 0.87.0
created: 2026-12-16 14:07
updated: 2026-12-16 14:30
tests:
  required: true
  links:
    - tests/test_epic_local.py
    - tests/test_mcp_server.py
---

# 000095 — Offline Local-Disk Fallback for spechatch_epic and CLI epic Commands

## 1. Intent & Problem

In `src/spechatch/mcp_server.py`, `SpechatchMCPToolset.epic_status()` and `SpechatchMCPToolset.epic_next()` (exposed via the consolidated `spechatch_epic` MCP tool) currently call the Incubator HTTP API directly (`client.get_epic_progress` / `client.get_epic_next`) with no local-disk fallback. The CLI handler `_cmd_epic()` in `src/spechatch/cli.py` has the same limitation.

Because of this, `spechatch_epic` is the **only** one of the 11 MCP tools that cannot run offline:
- `epic_next` was originally built for multi-agent/team dispatch on Incubator, filtering child specs that are both dependency-unblocked (`depends_on` satisfied) and unleased (not claimed by another developer/agent on another branch).
- `epic_status` rolls up live progress across branches from the Incubator ledger.

However, local-disk spec frontmatter already contains `id`, `kind`, `title`, `status`, `epic_id`, `depends_on`, `version`, and task counts (`tasks_done`, `tasks_total`). Adding a clean local-disk computation path and `remote: bool | None = None` support (mirroring `spechatch_context` and `spechatch_roadmap_sync`) enables **11 / 11 MCP tools** and `spechatch epic status|next` to work offline while preserving full Incubator multi-agent lease semantics when connected.

## 2. Scope & Non-Goals

### In Scope
- Adding a shared local-disk epic roll-up and DAG-readiness computation module (`src/spechatch/epic_local.py`) that operates on `discover_specs(config, cwd)` and mirrors the Incubator `EpicProgressView` and `EpicNextResponse` response shapes.
- Adding `remote: bool | None = None` support to `SpechatchMCPToolset.epic_status()`, `SpechatchMCPToolset.epic_next()`, and the `spechatch_epic` MCP tool in `src/spechatch/mcp_server.py`:
  - `remote=False`: strictly compute from local disk with zero network calls.
  - `remote=True`: query Incubator HTTP API and return `{"error": ...}` on failure (no silent fallback).
  - `remote=None` (default): honor `SPECHATCH_INCUBATOR_AUTO_SYNC` via `_resolve_remote(remote)` — compute locally when auto-sync is off, or query Incubator and fall back gracefully to local disk with a `remote_warning` field if Incubator is unreachable (`IncubatorClientError`).
- Adding local-disk fallback and `--remote` / `--local` flags to `spechatch epic status <epic_id>` and `spechatch epic next <epic_id>` in `src/spechatch/cli.py` (with matching behavior to `spechatch_epic`).
- Updating `docs/ai-agents-and-mcp.md` and `README.md` to document that all `11 / 11` MCP tools work locally without Incubator, while clearly noting that multi-agent soft leases (`claimed_by` / `lease_expires_at`) are only checked when connected to Incubator.
- Adding automated unit and integration tests in `tests/test_epic_local.py` and `tests/test_mcp_server.py` (including `000094` / `HF-0009` MCP schema token-budget and description-length guards).

### Out of Scope
- Emulating, storing, or synchronizing multi-agent soft leases (`claimed_by`, `lease_expires_at`) in local files or Git branches.
- Changing Incubator server routes (`/epics/{epic_id}`, `/epics/{epic_id}/next`) or their Pydantic models (`EpicProgressView`, `EpicNextResponse`).
- Moving `spechatch_epic` into `MCP_CORE_TOOLS` (the 5 core tools remain unchanged; `spechatch_epic` remains in the `full` profile).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a local repository with an epic (`kind: epic`) and child specs linked via `epic_id` across `open`, `active`, `complete`, and closed (`deferred` / `cancelled`) statuses plus `depends_on` relationships, **WHEN** `spechatch_epic(epic_id=<id>, action="status", remote=False)` is called with no Incubator configured, **THEN** it returns a structured roll-up dictionary containing `source="local"`, `leases_checked=False`, accurate counts (`total`, `done`, `active`, `open`, `closed`, `ready`, `blocked`), `derived_status` (`"draft"`, `"in_progress"`, or `"ready_to_close"`), and `children` ordered by `spec_id`.
- [x] **AC-2:** **GIVEN** a local epic whose `open` child specs include both dependency-blocked children (at least one `depends_on` target not in a `complete` status) and dependency-ready children (no `depends_on` or all targets in a `complete` status), **WHEN** `spechatch_epic(epic_id=<id>, action="next", remote=False)` is called, **THEN** it returns `{"epic_id": <id>, "source": "local", "leases_checked": False, "ready": [...]}` containing only the unblocked `open` child specs ordered by `spec_id`, excluding `active`, `complete`, `closed`, and blocked specs.
- [x] **AC-3:** **GIVEN** `spechatch_epic` invoked with `remote=None`, `remote=False`, or `remote=True`, **WHEN** `remote` resolution executes against local config and `SPECHATCH_INCUBATOR_AUTO_SYNC`, **THEN** (a) `remote=False` or `SPECHATCH_INCUBATOR_AUTO_SYNC=false` computes locally without HTTP calls; (b) `remote=None` with `SPECHATCH_INCUBATOR_AUTO_SYNC=true` and a reachable Incubator returns the Incubator payload with `source="remote"` and `leases_checked=True`; (c) `remote=None` with `SPECHATCH_INCUBATOR_AUTO_SYNC=true` and an `IncubatorClientError` falls back to local disk with `source="local"` and a non-empty `remote_warning`; and (d) `remote=True` on Incubator failure returns `{"error": ...}` without falling back.
- [x] **AC-4:** **GIVEN** a local repository with no Incubator server configured, **WHEN** `spechatch epic status <epic_id>` or `spechatch epic next <epic_id>` is run via CLI (default or `--local`), **THEN** both commands exit with code `0`, output the computed progress roll-up or ready-spec list from local disk (noting local/offline mode), and when `--remote` is explicitly passed without a reachable Incubator they exit with code `1` and print an error to `stderr`.
- [x] **AC-5:** **GIVEN** edge-case inputs—a non-existent `epic_id`, a non-epic spec ID passed to `epic_id`, an epic with `0` child specs, or a child spec with an unknown ID in `depends_on`—**WHEN** local epic `status` or `next` is evaluated, **THEN** a missing `epic_id` returns `{"error": ...}` (CLI exit `1`), an empty epic returns `total=0`, `derived_status="draft"`, and `ready=[]`, and an unresolved `depends_on` ID treats the child as blocked without raising an unhandled exception.
- [x] **AC-6:** **GIVEN** the updated `spechatch_epic` MCP tool schema with the added `remote` parameter, **WHEN** the MCP schema quality and token-budget tests in `tests/test_mcp_server.py` run, **THEN** all 11 tools preserve 4 boolean `ToolAnnotations`, every tool docstring stays within `[120, 240]` characters, every parameter description is `>= 20` characters, and the serialized `full` profile stays `<= 14,500` characters (`core <= 6,500`).

## 4. Edge Cases, Empty States & Error Handling

- **Missing or unknown `epic_id`:** Return `{"error": f"Epic '{epic_id}' not found in local specs."}` in MCP and print the error to `stderr` with exit code `1` in CLI.
- **ID exists on disk but `kind != "epic"`:** Return `{"error": f"Spec '{epic_id}' has kind '{spec.kind}', expected 'epic'."}` so callers get an explicit diagnostic rather than an empty `0/0` roll-up.
- **Epic with zero children:** `total=0`, `done=0`, `active=0`, `open=0`, `closed=0`, `ready=0`, `blocked=0`, `derived_status="draft"`, `children=[]`, `ready=[]`.
- **Status category mapping:** Use `config.statuses.definitions` (`complete`, `active`, `open`) plus closed terminal statuses (`deferred`, `cancelled`, `rejected`, `wontfix` — matching `routes_coordination._status_category`) so `closed` children are excluded from `required_total` when deriving `ready_to_close`, and `blocked` status in `active` increments `blocked`.
- **Unresolved `depends_on` target:** If a child lists a `depends_on` ID that does not exist in `discover_specs`, treat that dependency as unsatisfied (`blocked += 1`, excluded from `ready`).
- **Local vs. Remote lease caveat:** Local disk cannot know about active soft leases on unmerged branches; local responses always include `"source": "local"` and `"leases_checked": False` so agents and users know soft-lease filtering was not applied.
- **Parse errors in `specs/`:** Ignore unrelated parse errors when the target epic and its children parse cleanly, consistent with `discover_specs`.

## 5. Clarifications / Open Questions

- None. The offline local-disk fallback design, `remote` resolution semantics, and MCP token-budget constraints are fully aligned with existing `spechatch_context` / `spechatch_roadmap_sync` conventions.
