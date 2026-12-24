---
id: '000136'
kind: spec
title: Bounded Repair Loop, Stall Detection, and Human Review Package
status: done
version: 0.125.0
created: 2026-12-24 10:13
updated: '2026-12-24 10:31'
tests:
  required: true
  files:
    - tests/test_repair_loop_and_review_package.py
    - tests/test_readme_docs.py
promoted_from: BS-0008
---

# 000136 — Bounded Repair Loop, Stall Detection, and Human Review Package

## 1. Intent & Problem

SpecHatch provides deterministic evaluators (`spechatch verify`, `spechatch test run`, `spechatch security audit`), file-scoped `LL-*` lessons (`E-0010`), and selective upstream invalidation (`000135`). However, during automated or AI-agent-driven implementation loops, two operational gaps remain:

1. **No persisted attempt/defect ledger or stall detection:** Repeated verify/test failures do not track structured defect work orders across attempts, detect whether unresolved defect counts are shrinking vs. stalling/oscillating, or transition a stuck loop into an explicit terminal escalation verdict (`blocked` / `exhausted`) with `needs_human` escalation.
2. **Fragmented `in_review` handoff:** Human reviewers inspecting an `in_review` checkpoint have to stitch together spec metadata, AC completion, task counts, verify findings, stale upstream dependencies, matched `LL-*` lessons, and attempt history from separate commands rather than one deterministic **Human Review Package**.

Spec `000136` introduces a local, zero-LLM **Bounded Repair Loop & Stall Detection** engine (`.spechatch/runs/<spec_id>.json`, strictly gitignored) plus the one-command **`spechatch understand <id> --review-package`** bundle — without adding a 12th MCP tool.

## 2. Scope & Non-Goals

### In Scope
- **Config & Per-Spec Limits (`src/spechatch/config.py`, `src/spechatch/specs.py`, `docs/project-config-reference.md`):**
  - Add `max_attempts: int = 5` and `stall_threshold: int = 2` to `VerifyConfig`.
  - Allow optional `limits: dict[str, int]` (validating keys `max_attempts` / `stall_threshold` >= 1) in `SpecFrontmatter` and `SpecRecord` so individual specs can override global defaults.
- **Persisted Attempt/Defect Ledger & Stall Detector (`src/spechatch/repair_loop.py`):**
  - Strictly gitignored local ledger at `.spechatch/runs/<spec_id>.json` (atomic write, zero LLM calls).
  - Structured Pydantic contracts: `DefectItem` (`code`, `source`, `path`, `message`, `action`), `AttemptRecord` (`attempt_number`, `timestamp`, `verdict`, `unresolved_count`, `resolved_delta`, `defect_fingerprint`, `defects`), and `RunLedger` (`spec_id`, `max_attempts`, `stall_threshold`, `verdict`, `needs_human`, `consecutive_stalls`, `attempts`).
  - Deterministic terminal verdicts:
    - `accepted`: 0 defects on latest attempt.
    - `repair_needed`: defects > 0, attempts < `max_attempts`, and not stalled.
    - `blocked`: `consecutive_stalls >= stall_threshold` (unresolved count did not decrease OR identical `defect_fingerprint` repeated across consecutive attempts) → sets `needs_human = True`.
    - `exhausted`: `len(attempts) >= max_attempts` with defects still remaining → sets `needs_human = True`.
  - Helpers: `record_attempt(config, cwd, spec, defects) -> RunLedger`, `load_run_ledger(cwd, spec_id) -> RunLedger | None`, `reset_run_ledger(cwd, spec_id) -> bool`.
- **MCP & Verify Integration (`src/spechatch/mcp_server.py`):**
  - When `spechatch_verify(spec_id=...)` runs for a specific spec, record the structured defect work order into `.spechatch/runs/<spec_id>.json` and include `repair_loop` (`attempt`, `max_attempts`, `verdict`, `needs_human`, `consecutive_stalls`, `resolved_delta`) in the response — **zero new MCP tools** (11 `full` / 5 `core` preserved).
  - When `spechatch_context(spec_id=...)` runs for a focused spec with an existing run ledger, surface its compact `repair_loop` summary (`verdict`, `needs_human`, `attempt`, `max_attempts`).
- **One-Command Human Review Package (`src/spechatch/repair_loop.py`, `src/spechatch/cli.py`, `docs/cli-reference.md`):**
  - Add `--review-package` flag on `spechatch understand <id>` (compatible with `--json` and `-o <file>`), generating a deterministic Markdown or JSON **Human Review Package** consolidating:
    - Spec metadata, `content_hash`, `constitution_hash`, status, and version.
    - BDD Acceptance Criteria progress (`checked / total` + exact unchecked `AC-*` items) and `tasks.md` progress (`tasks_done / tasks_total`).
    - Live `spechatch verify` findings, stale `depends_on` status (`needs_revalidation` from `000135`), and matching active `LL-*` lessons (`E-0010`).
    - Repair loop attempt history (`attempts`, `verdict`, `needs_human`) from `.spechatch/runs/<spec_id>.json`.
    - Explicit human sign-off checklist (`approved` / `done` checkpoint).
- **Incubator SSE & Live Board Signal (`src/spechatch/incubator/routes_coordination.py`, `board_local.py`, `board.js`, `board.css`):**
  - Surface `needs_human: bool` and `repair_verdict: str | None` on local board nodes from `.spechatch/runs/<spec_id>.json`, rendering a crisp `needs human` badge on stalled/exhausted cards (keeping Incubator lease intact so a human explicitly inspects/takes over via `--force`).
  - Ensure `board.js` listens for `spec.stalled` SSE events.

### Out of Scope
- Auto-releasing Incubator leases on stall/exhaustion (resolved in `BS-0008`: keep lease intact + flag `needs_human`).
- Committing `.spechatch/runs/*.json` to Git (remains strictly ephemeral & gitignored).
- Adding a 12th MCP tool or a separate top-level CLI subcommand.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a spec with configured `verify.max_attempts` / `verify.stall_threshold` (or per-spec `limits:` override), **WHEN** consecutive failing verification attempts are recorded via `record_attempt()`, **THEN** `.spechatch/runs/<spec_id>.json` persists structured `DefectItem` work orders, computes `resolved_delta`, transitions to `blocked` (`needs_human=True`) on stall/repeated fingerprint, transitions to `exhausted` (`needs_human=True`) when `max_attempts` is reached, and transitions to `accepted` (`needs_human=False`) when 0 defects remain.
- [x] **AC-2:** **GIVEN** a spec with `.spechatch/runs/<spec_id>.json` telemetry, **WHEN** `spechatch_verify(spec_id=...)` and `spechatch_context(spec_id=...)` execute via MCP, **THEN** both responses include the compact `repair_loop` summary (`attempt`, `max_attempts`, `verdict`, `needs_human`) while preserving the **11 `full` / 5 `core`** MCP tool & schema budgets.
- [x] **AC-3:** **GIVEN** any spec with ACs, tasks, scoped `LL-*` lessons, or stale `depends_on` edges, **WHEN** `spechatch understand <id> --review-package` (with or without `--json` / `-o <file>`) executes, **THEN** it outputs a deterministic Human Review Package containing `content_hash`, `constitution_hash`, AC & task counts, verify findings, stale upstream IDs, matched `LL-*` lessons, attempt history, and human sign-off checklist.
- [x] **AC-4:** **GIVEN** a stalled/exhausted local spec, **WHEN** `build_local_board_data()` runs and `board.js` renders, **THEN** the board node carries `needs_human: true` and `repair_verdict`, and `board.js` renders the `needs human` badge without dropping or altering Kanban columns.
- [x] **AC-5:** **GIVEN** all changes implemented for `000136`, **WHEN** `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)` execute, **THEN** all checks pass with zero errors and `000136` tests are attributed cleanly.

## 4. Edge Cases, Empty States & Error Handling

- **Missing `.spechatch/runs/` directory:** `load_run_ledger()` returns `None` cleanly; `record_attempt()` creates `.spechatch/runs/` automatically on first write.
- **Corrupted JSON in `.spechatch/runs/<spec_id>.json`:** Gracefully ignored/reset rather than crashing `spechatch verify` or `spechatch board --local`.
- **Invalid per-spec `limits:` values (`<= 0` or unknown keys):** Rejected cleanly by `SpecFrontmatter` Pydantic validation.
- **Unlinked / zero-AC specs in `--review-package`:** Reports `0/0` ACs and `0/0` tasks cleanly without division-by-zero errors.

## 5. Clarifications / Open Questions

- None. All design choices were resolved in `BS-0008`.

## Origin

> Promoted from `BS-0008` ([specs/brainstorms/BS-0008-bounded-repair-loop-stall-detection-and-human-review-package.md](specs/brainstorms/BS-0008-bounded-repair-loop-stall-detection-and-human-review-package.md)) on 2026-12-24 10:13.
