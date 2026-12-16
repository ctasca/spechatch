# 000095 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/epic_local.py` (new module):**
  - Implement `_epic_status_category(config: ProjectConfig, status_name: str) -> Literal["complete", "closed", "active", "open"]` mirroring `routes_coordination._status_category` while honoring `config.statuses.definitions`.
  - Implement `_spec_to_local_child_view(spec: SpecRecord) -> dict[str, Any]` producing a compact child summary dict (`spec_id`, `kind`, `title`, `status`, `epic_id`, `version`, `tasks_done`, `tasks_total`, `depends_on`, `claimed_by: None`).
  - Implement `compute_local_epic_progress(config: ProjectConfig, cwd: Path, epic_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]`:
    - Calls `discover_specs(config, cwd)`.
    - Validates `epic_id` exists and has `kind == "epic"` (raises `LocalEpicError` otherwise).
    - Computes `total`, `done`, `active`, `open`, `closed`, `ready`, `blocked`, `derived_status` (`"ready_to_close"`, `"in_progress"`, `"draft"`), `children` (sorted by `spec_id`), and `ready_items` (open children with all `depends_on` in `"complete"`).
    - Returns `(progress_payload, ready_items)` where `progress_payload` includes `"source": "local"` and `"leases_checked": False`.
  - Implement `compute_local_epic_next(config: ProjectConfig, cwd: Path, epic_id: str) -> dict[str, Any]` returning `{"epic_id": epic_id, "source": "local", "leases_checked": False, "ready": ready_items}`.
- **`src/spechatch/mcp_server.py`:**
  - Update `SpechatchMCPToolset.epic_status(self, *, epic_id: str, remote: bool | None = None)` and `epic_next(self, *, epic_id: str, remote: bool | None = None)`:
    - Resolve `(use_remote, is_auto) = self._resolve_remote(remote)`.
    - When `use_remote` is `True`: attempt `self._client(config).get_epic_progress(...)` / `get_epic_next(...)`; on success attach `"source": "remote"` and `"leases_checked": True`; on `IncubatorClientError`: if `is_auto` is `True`, fall back to `compute_local_epic_progress` / `compute_local_epic_next` and attach `"remote_warning": str(exc)`; if `remote=True` (explicit), return `{"error": str(exc)}`.
    - When `use_remote` is `False`: call local helper directly (zero HTTP calls).
  - Update registered `spechatch_epic` tool signature to accept `remote: Annotated[bool | None, Field(description="Query Incubator (null=auto_sync, false=local).")] = None` and update docstring to remain within `[120, 240]` chars while keeping `full` profile schema `<= 14,500` chars.
- **`src/spechatch/cli.py`:**
  - Add mutually exclusive `--remote` / `--local` flags to `spechatch epic status` and `spechatch epic next` subparsers.
  - Update `_cmd_epic()` to use the same local/remote/auto-sync fallback pattern as `SpechatchMCPToolset`, printing a concise `(local)` indicator when served from local disk (and a warning to `stderr` when auto-sync falls back).
- **Documentation (`README.md`, `docs/ai-agents-and-mcp.md`):**
  - Update `spechatch_epic` rows/notes to show local-first support (`11 / 11` MCP tools work locally) with an explicit note that soft-lease filtering in `action="next"` requires Incubator.

## 2. Data Contracts & Dependencies

- **Local `action="status"` response shape:**
  ```json
  {
    "epic_id": "E-0001",
    "title": "...",
    "status": "in-progress",
    "derived_status": "in_progress",
    "total": 4,
    "done": 2,
    "active": 1,
    "open": 1,
    "closed": 0,
    "ready": 1,
    "blocked": 0,
    "children": [...],
    "source": "local",
    "leases_checked": false
  }
  ```
- **Local `action="next"` response shape:**
  ```json
  {
    "epic_id": "E-0001",
    "ready": [...],
    "source": "local",
    "leases_checked": false
  }
  ```
- **Optional fallback field:** `"remote_warning": "<IncubatorClientError message>"` when `remote=None` with `SPECHATCH_INCUBATOR_AUTO_SYNC=true` falls back to local disk.
- **Dependencies:** None added or changed. Uses existing `discover_specs`, `ProjectConfig`, and `SpechatchSettings` (`get_settings()` / `load_settings()`).

## 3. Test Strategy

- **`tests/test_epic_local.py` (new):**
  - Unit tests for `compute_local_epic_progress` and `compute_local_epic_next`:
    - Mixed child statuses (`open`, `active`, `blocked`, `done`, `deferred`) and `derived_status` transitions (`draft`, `in_progress`, `ready_to_close`).
    - DAG `depends_on` readiness filtering (satisfied, unsatisfied, unknown dependency ID).
    - Empty epic (`0` children), missing `epic_id`, and non-epic `spec_id` error handling.
  - CLI tests for `spechatch epic status` and `spechatch epic next` in local mode, `--local`, `--remote` failure, and auto-sync fallback.
- **`tests/test_mcp_server.py`:**
  - Tests for `spechatch_epic(action="status"|"next", remote=False)` offline execution without Incubator.
  - Tests for `remote=None` auto-sync success (`source="remote"`, `leases_checked=True`) and unreachable Incubator fallback (`source="local"`, `remote_warning` present).
  - Tests for `remote=True` strict failure (`{"error": ...}` without fallback).
  - Verify existing `HF-0009` description-length guard (`120–240` chars, `>= 20` chars/param) and `000094` token-budget guard (`full <= 14,500`, `core <= 6,500`) remain green.
- **Quality Gate:** Run `spechatch_test_run`, `spechatch_verify`, and `make check` (after user confirmation).
