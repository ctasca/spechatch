# 000095 — Atomic Tasks

- [x] **T1 — Implement local epic progress and DAG-readiness helper (`src/spechatch/epic_local.py`):** Add `LocalEpicError`, `compute_local_epic_progress()`, and `compute_local_epic_next()` mirroring Incubator `EpicProgressView` / `EpicNextResponse` with `source="local"` and `leases_checked=False`.
- [x] **T2 — Add `remote` resolution and local fallback to `spechatch_epic` (`src/spechatch/mcp_server.py`):** Update `SpechatchMCPToolset.epic_status()`, `epic_next()`, and the `spechatch_epic` MCP tool with `remote: bool | None = None`, graceful auto-sync fallback (`remote_warning`), and compact descriptions within `HF-0009` / `000094` bounds.
- [x] **T3 — Add local-disk fallback and `--remote` / `--local` flags to CLI `spechatch epic` (`src/spechatch/cli.py`):** Update `_cmd_epic()` and subparsers so `spechatch epic status` and `spechatch epic next` work offline and respect `--local` / `--remote` / auto-sync.
- [x] **T4 — Add comprehensive unit, CLI, and MCP tests (`tests/test_epic_local.py`, `tests/test_mcp_server.py`):** Cover all acceptance criteria (`AC-1` through `AC-6`), edge cases, and MCP schema token-budget guards.
- [x] **T5 — Update docs and verify quality gates:** Update `README.md` and `docs/ai-agents-and-mcp.md`, run `spechatch_test_run`, `spechatch_verify`, and `make check` (after user confirmation).
