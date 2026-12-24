---
id: BS-0008
kind: brainstorm
title: Bounded Repair Loop, Stall Detection, and Human Review Package
status: done
created: 2026-12-24 08:36
updated: 2026-12-24 10:13
tests:
  required: false
promoted_to: '000136'
---
# BS-0008 — Bounded Repair Loop, Stall Detection, and Human Review Package

## 1. Problem

SpecHatch already provides strong deterministic evaluators (`spechatch verify`, `spechatch inspect`, `spechatch test run`, `spechatch security audit`), strict BDD Acceptance Criteria (`AC-*`), and human-only approval checkpoints (`approved`, `done`).

However, during automated or AI-agent-driven implementation loops, two operational gaps remain:
1. **Unbounded or opaque retry loops:** When `spechatch verify` or `spechatch test run` fails repeatedly, there is no persisted **attempt/defect ledger** that records structured defect work orders across attempts, detects whether unresolved defects are actually shrinking vs. stalling/oscillating, or transitions a stalled spec into an explicit terminal escalation state (`blocked` / `exhausted`) instead of burning tokens endlessly.
2. **Fragmented `in_review` handoff:** When a spec is ready for a human `done` checkpoint, the human reviewer currently runs or reads separate outputs (`spechatch understand`, `spechatch verify --diff --lint-tests`, `spechatch test run`, `spechatch security audit`, `spechatch attest`) rather than inspecting one deterministic, self-contained **Human Review Package** anchored to exact artifact content hashes.

## 2. Options Considered

1. **Option A — Local Persisted Attempt/Defect Ledger + Structured Defect Work Orders:**
   - Persist per-spec verification/test attempt history locally under `.spechatch/runs/<spec_id>.json` (auto-gitignored, zero LLM calls) recording:
     - `attempt_number`, `max_attempts` (configurable in `spechatch.project.yml`, default e.g. `5`)
     - `verdict`: `accepted | repair_needed | blocked | exhausted`
     - `defects`: deterministic list of `{code, source, path, message, action}` aggregated from `spechatch verify`, `spechatch test run` (JUnit failures + matched `LL-*` lessons if `BS-0006` is present), and `spechatch security audit`
     - `progress_delta`: count of resolved vs. remaining vs. newly introduced defects
   - **Stall detection:** If `unresolved_count` does not decrease across `N` consecutive attempts (default `2`) or the exact same defect fingerprint repeats, automatically mark the run **`stalled` / `blocked`** and emit an escalation summary for human intervention instead of letting the agent loop blindly.
   - **Zero new MCP tools:** Expose attempt/defect summary and verdict inside existing `spechatch_verify` / `spechatch_test_run` / `spechatch_context` responses (preserving the 11 `full` / 5 `core` tool budget).
2. **Option B — One-Command Human Review Package (`spechatch review-package <id>` / `in_review` Bundle):**
   - Generate a deterministic Markdown/JSON **Human Review Package** for any spec entering `in_review`, consolidating:
     - Spec summary, `content_hash`, and `constitution_hash`
     - Checked vs. unchecked BDD Acceptance Criteria (`AC-*`) and task completion (`tasks_done / tasks_total`)
     - Latest `spechatch verify --diff --lint-tests`, `spechatch test run` attribution, and `spechatch security audit` verdicts
     - Attempt/defect history summary (how many repair attempts were needed, any matched `LL-*` lessons, any stale `depends_on` warnings from `BS-0007`)
     - Explicit sign-off checklist for the human checkpoint (`approved` / `done`)
3. **Option C — Full Harness+Loop Integration (Option A + Option B + Incubator Persistence, Live Board Indicators & Multi-Dev Concurrency):**
   - Combines Option A (persisted defect work orders + stall detection) and Option B (Human Review Package) with optional Incubator persistence:
     - Store attempt/verdict summaries in the Incubator ledger (`spec_attempts` / `run_verdict`) so the **Live Spec Board** (`--local` & Incubator UI) can display a compact **Stalled / Exhausted** alert badge on `in_progress` cards and surface the **Human Review Package** directly inside the `in_review` card drawer!
     - Emit post-commit SSE events (`spec.stalled`, `spec.review_ready`) and optional webhooks when an autonomous agent stalls or exhausts its retry budget.
     - **Bundled Skills & Templates (all 5 locales):** Update `spechatch-driven-development`, `spechatch-review`, `spechatch-triage`, and `specs/constitution.md` templates to instruct agents to honor `blocked`/`exhausted` verdicts and never self-certify completion.
     - **Multi-Developer Concurrency (`tests/test_concurrent_mcp_incubator_simulation.py`):** Extend the 5-dev concurrent simulation (SQLite, PostgreSQL 16, MySQL 8.4, MariaDB 11.4) to stress-test concurrent attempt/defect submissions, atomic `attempt_number` increments without race conditions, stall escalation SSE delivery, and concurrent `in_review` package generation across multiple agents.

## 3. Recommendation

Pursue **Option C** in two clean phases:
- **Phase 1 (Local-first):** Structured defect work orders, persisted `.spechatch/runs/<spec_id>.json` attempt ledger with deterministic stall/exhaustion detection, and the one-command **Human Review Package** (Option A + Option B, zero new MCP tools).
- **Phase 2 (Incubator + Live Board + Concurrency):** Incubator attempt ledger persistence, Live Spec Board `Stalled/Exhausted` badge & `in_review` drawer, post-commit SSE/webhook alerts, 5-locale skill updates, and full multi-DB concurrency tests in `tests/test_concurrent_mcp_incubator_simulation.py`.

## 4. Open Questions

All open questions resolved:
- **Attempt & stall limits:** Global defaults in `spechatch.project.yml` (`verify.max_attempts: 5`, `verify.stall_threshold: 2`) with optional per-spec frontmatter `limits: { max_attempts, stall_threshold }` override.
- **Incubator lease on stall/exhaustion:** Keep the lease intact and flag `needs_human` / emit `spec.stalled` SSE so a human explicitly reviews, releases, or takes over via `--force`.
- **CLI surface for Human Review Package:** Add `--review-package` flag on `spechatch understand <id>` (supporting `--json` and `-o <file>`) to keep the CLI compact.
- **Attempt telemetry storage:** Keep `.spechatch/runs/<spec_id>.json` strictly gitignored (ephemeral execution telemetry), with optional Markdown/JSON export for `in_review` checkpoints.

> Promoted to `000136` ([specs/000136-bounded-repair-loop-stall-detection-and-human-review-package/specification.md](specs/000136-bounded-repair-loop-stall-detection-and-human-review-package/specification.md)) on 2026-12-24 10:13.
