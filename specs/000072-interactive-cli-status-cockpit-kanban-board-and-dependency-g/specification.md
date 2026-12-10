---
id: '000072'
kind: spec
title: Interactive CLI status cockpit, Kanban board, and dependency graph (spechatch status)
status: done
version: 0.67.0
authors:
  - ctasca
created: '2026-12-10 14:33'
updated: '2026-12-10 15:14'
files:
  - src/spechatch/status_view.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
  - README.md
tests:
  required: true
  files:
    - tests/test_status_cli.py
---

# 000072 — Interactive CLI Status Cockpit, Kanban Board & Dependency Graph (`spechatch status`)

## 1. Problem Statement

Developers and team leads using `spechatch` currently need to run several separate commands (`roadmap diff`, `decisions list`, `version show`, `verify`, `epic status`) to get a quick picture of repository health, active specs, task progress, active architectural decisions, and recent releases.

Adding a fast, local-first **`spechatch status`** command provides a single "morning cockpit" terminal view — with optional **Kanban board (`--board`)**, **epic & dependency graph (`--graph`)**, **JSON (`--json`)**, and optional **Incubator live enrichment (`--remote` / `--local`)** — using zero third-party TUI dependencies.

## 2. Scope & CLI Contract

```bash
spechatch status \
  [--board | --graph] \
  [--epic EPIC_ID] \
  [--recent N] \
  [--remote | --local] \
  [--no-color] \
  [--json]
```

### Options & Behavior

| Flag | Default | Description |
| :--- | :--- | :--- |
| *(default)* | Cockpit | Renders the morning cockpit: project header box (name, version, Git branch, mode), health/drift strip (roadmap drift, agent compiler drift, active decisions count, completion progress bar), active/open specs with task bars, active architectural decisions, and recently shipped specs. |
| `--board` | `False` | Renders a 3-column terminal Kanban board (`OPEN` \| `IN PROGRESS` \| `DONE · RECENT`) showing spec IDs, titles, statuses, and task progress bars. Mutually exclusive with `--graph`. |
| `--graph` | `False` | Renders an epic & `depends_on` dependency tree showing child specs grouped under epics, standalone dependency chains, and `[ready]` / `[blocked by ...]` / `[done]` badges. Mutually exclusive with `--board`. |
| `--epic` | `None` | Optional epic ID filter (scopes active specs, board, or graph to that epic and its children). |
| `--recent` | `5` | Number of recently shipped specs to display in the cockpit / board `DONE` column (`>= 0`). |
| `--remote` / `--local` | Auto | Enrich status with live Incubator state (online/offline indicator, active teammate claims/leases, and regressed spec IDs). Honors `SPECHATCH_INCUBATOR_AUTO_SYNC` when omitted; `--local` forces strictly offline mode; gracefully falls back to local with a warning if offline in auto-sync mode. |
| `--no-color` | `False` | Disable ANSI color escape codes (also auto-disabled when `NO_COLOR` is set or `stdout` is not a TTY). |
| `--json` | `False` | Output the full structured `StatusSnapshot` JSON object to `stdout`. |

### Design Invariants & Edge Cases

1. **Zero external TUI dependencies:** Pure Python stdlib ANSI colors + Unicode box-drawing/progress bars (`█`, `░`, `╭─╮`, `├──`, `└──`), with automatic ASCII fallback (`#`, `-`, `+--+`, `|--`, `` `-- ``) when `stdout.encoding` is non-UTF-8 (e.g. legacy Windows `cp1252`).
2. **Color hygiene:** Emit ANSI color codes **only** when `stdout.isatty()` is `True`, `--no-color` is `False`, and `NO_COLOR` env var is unset. Never emit ANSI codes in `--json` mode or redirected pipes.
3. **Empty repository handling:** A newly initialized repo with 0 specs renders a clean empty-state cockpit/board/graph and exits `0` without dividing by zero.
4. **Remote fallback:** With `--remote` explicitly passed and Incubator unreachable, emit a clear error on `stderr` and exit `1`. When triggered implicitly via `SPECHATCH_INCUBATOR_AUTO_SYNC=true`, warn on `stderr` and render the local status cleanly (exit `0`).
5. **Decision integration:** Displays active architectural decisions (`status == "active"`) read locally via `collect_decisions(specs, status="active")` without requiring Incubator DB persistence.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repo with completed, in-progress, and draft specs plus active/superseded architectural decisions, **WHEN** the user runs `spechatch status`, **THEN** it renders the header box (project, version, mode, completion percentage), health/drift summary (roadmap & compiler status, active decisions count), active/open specs with task progress bars, active decisions (excluding superseded), and recently shipped specs.
- [x] **AC-2:** **GIVEN** `spechatch status --board`, **WHEN** invoked on a repo with specs across `open`, `active`, and `complete` categories, **THEN** it renders a clean 3-column Kanban board (`OPEN`, `IN PROGRESS`, `DONE · RECENT`) respecting `--recent N` and `--epic EPIC_ID`.
- [x] **AC-3:** **GIVEN** specs with `epic_id` and `depends_on` relationships (including completed and incomplete prerequisites), **WHEN** the user runs `spechatch status --graph`, **THEN** it renders an epic & dependency tree clearly labeling `[done]`, `[ready]`, and `[blocked by ...]` specs.
- [x] **AC-4:** **GIVEN** `spechatch status --json`, **WHEN** invoked, **THEN** it prints valid JSON containing `project`, `version`, `branch`, `mode`, `health`, `summary`, `active_specs`, `active_decisions`, `recent_shipped`, and `epics` with zero ANSI escapes.
- [x] **AC-5:** **GIVEN** a repo with 0 specs, or a non-UTF-8 stream (`cp1252`), or `--no-color` / non-TTY stdout, **WHEN** `spechatch status` runs, **THEN** it exits `0` with clean empty-state handling, ASCII fallback without `UnicodeEncodeError`, and zero ANSI escape codes.
- [x] **AC-6:** **GIVEN** updated `src/spechatch/manpage.py`, `docs/cli-reference.md`, and `README.md`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and tests pass with 0 issues.

## 4. Out of Scope

- Full-screen interactive keyboard-navigated TUI (`curses` / `textual`).
- Persisting architectural decisions in the Incubator database (handled separately if needed in a future spec).
