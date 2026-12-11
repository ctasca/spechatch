---
id: '000075'
kind: spec
title: ROADMAP.md Architectural Decisions Ledger and Roadmap Summarize Integration
status: done
epic_id: E-0004
depends_on:
  - '000073'
version: 0.70.0
authors:
  - ctasca
created: '2026-12-11 10:45'
updated: '2026-12-11 11:33'
files:
  - src/spechatch/roadmap.py
  - src/spechatch/roadmap_summary.py
  - src/spechatch/locales/en-US.json
  - src/spechatch/locales/es-ES.json
  - src/spechatch/locales/it-IT.json
  - src/spechatch/locales/fr-FR.json
  - src/spechatch/locales/de-DE.json
tests:
  required: true
  files:
    - tests/test_roadmap_decisions.py
---

# 000075 — `ROADMAP.md` Architectural Decisions Ledger and `roadmap summarize` Integration

## 1. Problem Statement

Teams using `spechatch decisions` now have a clean standalone registry (`specs/decisions/DEC-0001-*.md`) and Incubator sync, but humans browsing GitHub still have to inspect individual decision files or run the CLI to see which architectural decisions are active, which version introduced them, what alternatives were rejected, and which specs they affect. Meanwhile, `spechatch roadmap summarize` reports do not highlight architectural decisions recorded during a sprint or release window.

## 2. Scope & Contracts

### 2.1. `## Architectural Decisions` Section in `specs/ROADMAP.md`

- Deterministically rendered by `render_roadmap_markdown(...)` during `spechatch roadmap sync` (and MCP `spechatch_roadmap_sync`) across all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
- **Omitted cleanly when a repository has `0` decisions** so repos that do not use decisions stay unchanged.
- **Active Decisions Table:**
  - Columns (localized via `locales/*.json`):
    `| ID | Version | Date | Status | Choice | Rejected | Affected Specs | Scope |`
  - `ID` is a relative Markdown link to the standalone decision file (`decisions/DEC-0001-slug.md`) or owning spec file.
  - `Version` shows `v<version>` (or `-` when unset); `Date` shows `YYYY-MM-DD` (trimmed from `created`, or `-`).
  - `Scope` displays up to 2 backticked globs (truncating extras as `… (+N)` to keep rows scannable).
  - Sorted deterministically by decision ID.
- **Superseded / Deprecated Decisions:**
  - Rendered below the active table inside a collapsible `<details><summary>Superseded / Deprecated Decisions (N)</summary>` block with the same table columns (showing `superseded → DEC-0002` in `Status` when `superseded_by` is set), keeping `ROADMAP.md` concise as history grows.
- **Drift Detection:** Because `diff_roadmap()` compares against `render_roadmap_markdown()`, adding/superseding/deprecating a decision automatically surfaces roadmap drift until `spechatch roadmap sync` runs.

### 2.2. `spechatch roadmap summarize` Integration

- `build_roadmap_summary(...)` in `src/spechatch/roadmap_summary.py` collects unified decisions (`collect_decisions(..., status="all", config=config, cwd=cwd)`), filtering by the report's optional `--since` / `--until` date range (using decision `created` date when present) or `--epic` (matching decisions linked to specs in the filtered epic).
- `RoadmapSummary` includes `decisions: list[SummaryDecision]` (JSON output includes them cleanly).
- Markdown, HTML, and plain-text summary renderers include a concise **Architectural Decisions** section when decisions exist in the summary window (prioritizing active decisions with `ID`, `Version`, `Choice`, `Rejected`, and `Affected Specs`, especially valuable for `--audience engineering`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repository with active, superseded, and deprecated decisions (both standalone and inline), **WHEN** `spechatch roadmap sync` runs, **THEN** `specs/ROADMAP.md` deterministically renders an `## Architectural Decisions` table for active decisions with clickable relative links (`ID | Version | Date | Status | Choice | Rejected | Affected Specs | Scope`) and a collapsible `<details>` block for superseded/deprecated decisions.
- [x] **AC-2:** **GIVEN** a repository with `0` decisions, **WHEN** `spechatch roadmap sync` runs, **THEN** `specs/ROADMAP.md` omits the `## Architectural Decisions` section completely (100% backward-compatible with existing roadmaps).
- [x] **AC-3:** **GIVEN** `spechatch roadmap sync --lang it-IT` (and `es-ES`, `fr-FR`, `de-DE`), **WHEN** rendered with decisions present, **THEN** the section heading, column headers, and collapsed summary label are localized across all 5 supported locales.
- [x] **AC-4:** **GIVEN** a repository with decisions created inside the target date/epic window, **WHEN** `spechatch roadmap summarize --format markdown|html|json|text` runs, **THEN** the summary includes the in-window architectural decisions cleanly without breaking existing CSV or empty-decision summaries.
- [x] **AC-5:** **GIVEN** all changes and tests in `tests/test_roadmap_decisions.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and tests pass with 0 issues.

## 4. Out of Scope

- Adding new MCP tools (MCP surface remains strictly 19 tools).
- Interactive `-i` decision wizard and `?keyword` scope picker (Spec `000076`).
