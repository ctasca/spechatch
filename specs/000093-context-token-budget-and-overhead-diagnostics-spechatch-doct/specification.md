---
id: "000093"
kind: spec
title: Context token budget and overhead diagnostics (spechatch doctor --tokens)
status: done
version: 0.85.0
created: 2026-12-15 16:12
updated: 2026-12-15 16:23
completed: 2026-12-15
tests:
  required: true
  paths:
    - tests/test_doctor_and_cli_auto_sync.py
files:
  - src/spechatch/doctor.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
contracts:
  - TokenBreakdownItem
  - TokenBudgetReport
  - compute_token_budget
---

# 000093 — Context token budget and overhead diagnostics (`spechatch doctor --tokens`)

## 1. Intent & Problem

Teams adopting Spec-Driven Development with AI coding agents frequently ask: **"How many context tokens do our rules, skills, decisions, and MCP server actually consume per session?"**

Today, developers have no deterministic way to inspect their repository's static AI context footprint or catch always-on rule bloat (for example, enabling too many always-on rule packs in `.agents/rules/` or running the 19-tool `full` MCP profile when the 5-tool `core` profile would cut schema overhead by ~68%).

This specification adds a deterministic, zero-LLM `--tokens` flag to `spechatch doctor` (with optional `--token-budget N` threshold override) that computes and reports the repository's static per-session token footprint across:
- Always-on rules (`.agents/rules/*.md`),
- Always-visible skill frontmatter summaries (`.agents/skills/*/SKILL.md` YAML frontmatter),
- Global active architectural decisions (`DEC-*` without a file-glob `scope:`),
- MCP server tool schemas for the active `SPECHATCH_MCP_PROFILE` (`full` vs `core`, gracefully skipping MCP schema measurement if the optional `[mcp]` extra is not installed).

## 2. Scope & Non-Goals

### In Scope
- **Deterministic token estimator (`src/spechatch/doctor.py`):**
  - Pydantic models: `TokenBreakdownItem(layer, count, chars, est_tokens, note)` and `TokenBudgetReport(items, always_on_tokens, mcp_profile, mcp_tokens, total_session_tokens, core_mcp_tokens, full_mcp_tokens, budget_limit, exceeded)`.
  - Zero new third-party dependencies — uses deterministic `max(1, round(chars / 4))` when `chars > 0` (`0` when `chars == 0`), matching standard ~4 chars/token estimation across English/code/JSON.
  - `compute_token_budget(cwd, *, config, settings, budget_limit=4000) -> TokenBudgetReport`:
    - Scans `.agents/rules/*.md` for always-on rules (excluding rules with `trigger: manual` or `trigger: glob` if frontmatter specifies a non-always-on trigger).
    - Scans `.agents/skills/*/SKILL.md` YAML frontmatter headers only (the always-visible catalog metadata, not on-demand skill bodies).
    - Counts active global `DEC-*` decisions (decisions with empty `scope`) when `config` is loaded.
    - Measures serialized JSON schema size of `create_mcp_server(cwd, profile="full")` and `profile="core"` when the `mcp` extra is installed (gracefully records `mcp_tokens=0` with a note if `mcp` is not installed).
  - Adds a `tokens` `DoctorCheck` to `DoctorReport` when `include_tokens=True`:
    - `status="ok"` when `always_on_tokens <= budget_limit`.
    - `status="warn"` when `always_on_tokens > budget_limit`, with an actionable hint suggesting pruning always-on rules, moving rules to glob-scoped or on-demand skills, or switching to `SPECHATCH_MCP_PROFILE=core`.
  - Attaches optional `token_budget: TokenBudgetReport | None = None` to `DoctorReport` so `--json` emits the full structured breakdown.
- **CLI & formatting (`src/spechatch/cli.py`):**
  - Add `--tokens` (`action="store_true"`) and `--token-budget` (`type=int`, default `4000`) flags to `spechatch doctor`.
  - When `--tokens` is passed in human-readable mode, print a clean aligned token breakdown table below the doctor checks (including a one-line comparison of `core` vs `full` MCP profile savings when `[mcp]` is installed, and noting that static overhead is fixed per session, not per spec).
- **Documentation:** Update `src/spechatch/manpage.py`, regenerate `docs/cli-reference.md`, and update `README.md`.

### Non-Goals
- Adding `tiktoken` or any external tokenizer dependency.
- Measuring live LLM API billing or dynamic conversation turns (this measures static per-session context overhead deterministically).
- Adding any new MCP tool (MCP server stays at 19 tools).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a SpecHatch repository with synced `.agents/rules/*.md` and `.agents/skills/*/SKILL.md`, **WHEN** the user runs `spechatch doctor --tokens --skip-remote`, **THEN** the command exits `0`, includes a `tokens` check, and prints a formatted breakdown table showing estimated tokens for always-on rules, skill frontmatter, global decisions, and MCP tool schemas (`full` vs `core`).
- [x] **AC-2:** **GIVEN** a repository with `--tokens --json`, **WHEN** `spechatch doctor --tokens --skip-remote --json` runs, **THEN** the JSON output includes a `token_budget` object conforming to `TokenBudgetReport` with non-negative `chars` and `est_tokens` per layer and `total_session_tokens`.
- [x] **AC-3:** **GIVEN** a repository whose always-on rules + global context exceed `--token-budget N` (e.g. `--token-budget 100`), **WHEN** `spechatch doctor --tokens --token-budget 100 --skip-remote` runs, **THEN** the `tokens` check emits `status="warn"` with an actionable hint to trim always-on rules or use `--profile core` (and `--strict` exits `1`).
- [x] **AC-4:** **GIVEN** a repository where `--tokens` is **not** passed, **WHEN** `spechatch doctor --skip-remote` runs, **THEN** existing `DoctorReport` checks and JSON output remain backward-compatible (`token_budget` is `None` and no `tokens` check is added).
- [x] **AC-5:** **GIVEN** an environment where the optional `[mcp]` extra is unavailable, **WHEN** `compute_token_budget()` runs, **THEN** it completes cleanly without raising `ImportError` and reports `mcp_tokens == 0` with an explanatory note.

## 4. Edge Cases, Empty States & Error Handling

- **Missing `.agents/` directory:** Returns `0` files / `0` tokens cleanly without error.
- **Non-positive `--token-budget` (`<= 0`):** CLI prints a clear error to stderr and exits `1`.
- **Missing `[mcp]` extra:** Caught via `ImportError` / `MCPServerError`; MCP row shows `0` tokens with note `"mcp extra not installed"`.
- **On-demand skills:** Only YAML frontmatter (`--- ... ---`) is counted in always-visible tokens; full `SKILL.md` bodies are excluded since they load on demand.

## 5. Clarifications / Open Questions

- None — scope, zero-dependency estimation, opt-in `--tokens` flag, and backward compatibility are fully specified.
