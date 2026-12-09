---
id: '000069'
kind: spec
title: Audience-aware roadmap summary reports (spechatch roadmap summarize)
status: done
version: 0.64.0
authors:
- ctasca
created: '2026-12-09 11:58'
updated: '2026-12-09 13:03'
files:
  - src/spechatch/roadmap_summary.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
  - README.md
tests:
  required: true
  files:
    - tests/test_roadmap_summarize.py
---

# 000069 — Audience-Aware Roadmap Summary Reports (`spechatch roadmap summarize`)

## 1. Problem Statement

Every specification in `specs/` already contains structured metadata (`id`, `kind`, `title`, `status`, `version`, `authors`, `epic_id`, `created`, `updated`, `files`, `linked_tests`, `tasks_done`/`tasks_total`) and prose summaries. However, producing a sprint review, release digest, or executive update still requires reading `ROADMAP.md` and summarizing entries by hand.

Adding **`spechatch roadmap summarize`** turns verified Git specifications into instant, deterministic, audience-tailored reports across multiple output formats and date ranges—with zero external LLM calls or server dependencies.

## 2. Scope & CLI Contract

Add a new `summarize` subcommand under `spechatch roadmap`:

```bash
spechatch roadmap summarize \
  [--audience engineering|stakeholders] \
  [--format markdown|html|json|text|csv] \
  [--from YYYY-MM-DD] \
  [--to YYYY-MM-DD] \
  [--status STATUS] \
  [--epic EPIC_ID] \
  [-o / --output PATH]
```

### Options & Behavior

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--audience` | `engineering` | Target readership: `engineering` (full spec IDs, SemVer, authors, task progress, linked files & tests, status breakdown) or `stakeholders` (executive KPI strip, grouped by Epics / Capabilities / Fixes, 1–2 sentence prose excerpts, hides internal paths and task counters). |
| `--format` | `markdown` | Output format: `markdown`, `html` (self-contained single-file styled HTML report, print-to-PDF ready, XSS-escaped), `json` (structured report object), `text` (plain terminal/email summary), or `csv` (spreadsheet-ready rows). |
| `--from` | `None` | Inclusive start date (`YYYY-MM-DD`). Filters specs whose effective date (`updated`, falling back to `created`) is `>= from`. |
| `--to` | `None` | Inclusive end date (`YYYY-MM-DD`). Filters specs whose effective date (`updated`, falling back to `created`) is `<= to`. |
| `--status` | `None` | Optional status filter (e.g. `done`, `in_progress`). Repeatable or comma-separated. When omitted, summarizes all matching specs grouped into **Shipped** (`complete` category) vs. **In Progress / Open** (`active`/`open` categories). |
| `--epic` | `None` | Optional epic ID filter (includes the epic and all specs with `epic_id == EPIC_ID`). |
| `-o`, `--output` | `None` | Write the rendered report to `PATH` (creating parent directories if needed) instead of printing to `stdout`. |

### Design Invariants & Edge Cases

1. **Date validation:** Invalid date formats (anything other than `YYYY-MM-DD`) or `--from > --to` fail fast with exit code `1` and a clear error on `stderr`.
2. **Date matching:** Extracts the `YYYY-MM-DD` date prefix from `spec.updated` (falling back to `spec.created`). Specs lacking both timestamps are excluded only when `--from` or `--to` is explicitly supplied.
3. **Empty result handling:** When no specs match the requested filters/date window, emit a valid, well-formed empty report (exit code `0`) rather than crashing.
4. **Prose excerpt extraction (for `stakeholders` & `json`):** Extracts the complete opening non-heading, non-frontmatter narrative paragraph from `specification.md` (preferring `## Problem Statement` / `## Summary` / `## Overview` / `## Incident Summary`), stripped of raw Markdown formatting without mid-sentence truncation.
5. **HTML safety:** All dynamic fields in `--format html` are strictly escaped via `html.escape(..., quote=True)` with zero external CDN dependencies.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repo with completed and active specs across multiple kinds (`epic`, `spec`, `bugfix`, `hotfix`), **WHEN** the user runs `spechatch roadmap summarize --audience engineering` and `spechatch roadmap summarize --audience stakeholders`, **THEN** `engineering` includes spec IDs, versions, authors, tasks, and file/test counts, while `stakeholders` renders an executive KPI summary with prose excerpts and omits raw file paths and task counters.
- [x] **AC-2:** **GIVEN** `--format` set to `markdown`, `html`, `json`, `text`, or `csv`, **WHEN** `spechatch roadmap summarize --format <fmt>` runs, **THEN** each format produces valid, well-structured output (valid JSON object, valid CSV with header row, self-contained HTML with escaped entities, clean Markdown, and readable plain text).
- [x] **AC-3:** **GIVEN** specs with distinct `created`/`updated` dates, **WHEN** `--from YYYY-MM-DD` and/or `--to YYYY-MM-DD` are supplied, **THEN** only specs within the inclusive date window are included; invalid date strings or `--from > --to` exit with code `1` and a clear error on `stderr`.
- [x] **AC-4:** **GIVEN** `--status`, `--epic`, and `-o / --output PATH`, **WHEN** combined on `spechatch roadmap summarize`, **THEN** the report is filtered accurately and written to `PATH` (creating parent directories if needed).
- [x] **AC-5:** **GIVEN** a filter matching 0 specs, **WHEN** `spechatch roadmap summarize` runs in any format, **THEN** it exits `0` with a clean empty-state report.
- [x] **AC-6:** **GIVEN** updated `src/spechatch/manpage.py`, `docs/cli-reference.md`, and `README.md`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and tests pass with 0 issues.

## 4. Out of Scope

- Calling external LLM APIs to rewrite summaries (users can pipe `--format json` or `--format markdown` into any LLM if desired).
- Exporting binary `.pdf` or `.docx` directly (use `--format html` + browser Print-to-PDF).
