---
id: '000143'
kind: spec
title: Evidence-Based Sprint and Release Retrospectives (spechatch retro)
status: done
version: 0.131.0
created: 2026-12-25 10:57
updated: '2026-12-25 11:15'
tests:
  required: true
  paths:
    - tests/test_retro.py
    - tests/test_agent_catalog.py
---

# 000143 — Evidence-Based Sprint and Release Retrospectives (`spechatch retro`)

## 1. Intent & Problem

Engineering retrospectives often rely on ad-hoc recollection rather than objective lifecycle data. Meanwhile, `spechatch` already captures rich, verifiable delivery truth in Git: shipped features vs. bugfixes/hotfixes, repair-loop stall telemetry (`000136`), post-merge `Change Delta` revisions, blocked or stale specs, architectural decisions (`DEC-*`), and retrospective lessons learned (`LL-*`).

Adding an offline-first, deterministic `spechatch retro` CLI command (paired with a localized `spechatch-retro` core skill) turns that recorded lifecycle data into an evidence-based sprint, release, or epic retrospective — highlighting what went well, concrete friction hotspots, memory gaps (defects without `LL-*` lessons), and actionable next steps.

## 2. Scope & Non-Goals

### In Scope
- **Retrospective engine (`src/spechatch/retro.py`):**
  - Typed Pydantic models: `RetroSpecItem`, `RetroFrictionItem`, `RetroMemorySummary`, `RetroDeliveryMetrics`, `RetroReport`.
  - `build_retro_report(config, cwd, *, date_from=None, date_to=None, epic_id=None)` collecting:
    1. **Delivery & Defect Mix:** total specs in window, shipped/active/open/closed counts, shipped breakdown by kind (`spec`, `epic`, `bugfix`, `hotfix`), and defect ratio percentage.
    2. **Friction Hotspots:** specs with repair-loop stalls / `needs_human` / multi-attempt loops (`load_run_ledger`), post-merge `Change Delta` revisions, `blocked` status, stale upstream dependencies (`needs_revalidation`), and shipped `bugfix`/`hotfix` defects.
    3. **Captured Memory & Gaps:** `DEC-*` decisions and `LL-*` lessons linked to or updated in the window, plus `defects_without_lessons` (`BUG-*` / `HF-*` shipped in the window with no `LL-*` referencing them via `source_spec`).
    4. **Actionable Recommendations:** deterministic suggestions referencing exact spec IDs and follow-up commands (`spechatch lessons add --source-spec ...`, `spechatch clarify`, etc.).
  - Renderers: `render_retro_markdown(report)`, `render_retro_text(report)`, and `report.model_dump_json(indent=2)`.
- **CLI command (`src/spechatch/cli.py`):**
  - `spechatch retro [--since 7d|2w|1m | --from YYYY-MM-DD] [--to YYYY-MM-DD] [--epic E-XXXX] [--format markdown|json|text] [-o PATH]`
  - Reuses `parse_since_window()` from `src/spechatch/roadmap_summary.py`; rejects mutually exclusive `--since` and `--from` with exit code `1`.
- **Bundled core skill (`spechatch-retro`):**
  - Register `spechatch-retro` (`tier="core"`) in `SKILL_CATALOG` (`src/spechatch/agents.py`) with 5-locale templates (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
  - Dogfood `spechatch-retro` in `spechatch.project.yml`, unignore in `.gitignore`, and sync `.agents/skills/spechatch-retro/SKILL.md`.
- **Tests (`tests/test_retro.py`, `tests/test_agent_catalog.py`):**
  - Full unit & CLI coverage for date windows, epic filtering, friction hotspots, defect-without-lesson detection, Markdown/Text/JSON/file output, empty windows, and 5-locale `spechatch-retro` skill rendering.

### Out of Scope
- Adding new MCP tools or modifying the 11-tool (`full`) / 5-tool (`core`) MCP surface budget.
- LLM-generated narrative text inside the CLI (CLI remains 100% deterministic & offline-first; AI narration is handled by the `spechatch-retro` skill reading `--format json`).
- Persisting retro documents in Incubator DB tables.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repository with shipped specs, bugfixes/hotfixes, decisions (`DEC-*`), lessons (`LL-*`), and repair-loop ledgers, **WHEN** running `spechatch retro --format json` (optionally with `--since`, `--from`/`--to`, or `--epic`), **THEN** the command exits `0` offline and emits valid JSON containing `delivery`, `friction_hotspots`, `memory` (including `defects_without_lessons`), and deterministic `action_items`.
- [x] **AC-2:** **GIVEN** a shipped `BUG-*` or `HF-*` spec in the retro window with no `LL-*` lesson citing it in `source_spec`, **WHEN** running `spechatch retro`, **THEN** that defect ID is listed in `memory.defects_without_lessons` and `action_items` recommends `spechatch lessons add --source-spec <ID>`.
- [x] **AC-3:** **GIVEN** `spechatch retro --format markdown` (default), `--format text`, or `-o <path>`, **WHEN** executed on a populated or empty window, **THEN** Markdown and plain-text reports render cleanly with zero crashes, `-o <path>` writes the report to disk, and combining `--since` with `--from` exits `1` with a clear error message.
- [x] **AC-4:** **GIVEN** the bundled agent catalog and all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), **WHEN** rendering `spechatch-retro`, **THEN** `spechatch-retro` is registered as `tier="core"` in `SKILL_CATALOG`, renders valid YAML frontmatter and `spechatch retro --format json` instructions in all 5 locales, and syncs cleanly into `.agents/skills/spechatch-retro/SKILL.md`.

## 4. Edge Cases, Empty States & Error Handling

- **Empty window (zero matching specs):** Exits `0` cleanly, sets `defect_ratio_pct = 0.0`, and renders a clear empty-window notice without dividing by zero.
- **Mutually exclusive `--since` and `--from`:** Exits `1` with `Error: --since and --from cannot be used together.` on `stderr`.
- **Invalid `--since` / `--from` / `--to` date format:** Exits `1` with a clear validation error on `stderr`.
- **Missing `.spechatch/runs/` or `specs/lessons/` directories:** Handled gracefully as zero repair ledgers / zero lessons.

## 5. Clarifications / Open Questions

- None. Reuses existing `parse_since_window()`, `discover_specs()`, `collect_decisions()`, `collect_lessons()`, and `load_run_ledger()` primitives.
