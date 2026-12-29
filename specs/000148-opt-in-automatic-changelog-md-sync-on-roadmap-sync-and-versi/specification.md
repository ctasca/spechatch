---
id: '000148'
kind: spec
title: Opt-In Automatic CHANGELOG.md Sync on Roadmap Sync and Version Bump
status: done
version: 0.135.0
estimate: 5
created: 2026-12-29 12:37
updated: '2026-12-29 12:54'
scope:
  - src/spechatch/config.py
  - src/spechatch/changelog.py
  - src/spechatch/verify.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - spechatch.project.yml
  - docs/project-config-reference.md
  - docs/cli-reference.md
  - tests/test_changelog.py
  - tests/test_verify.py
tests:
  required: true
  paths:
    - tests/test_changelog.py
    - tests/test_mcp_server.py
promoted_from: NTH-0005
---

# 000148 — Opt-In Automatic `CHANGELOG.md` Sync on Roadmap Sync and Version Bump

## 1. Intent & Problem

Today `spechatch changelog -o CHANGELOG.md` is strictly manual, so `CHANGELOG.md` can silently drift behind `specs/ROADMAP.md` and `pyproject.toml` unless every contributor or AI agent remembers to run it before committing.

Adding an opt-in configuration (`paths.changelog_file` + `changelog.auto_sync`), matching CLI flags (`--changelog` / `--no-changelog`) on `spechatch roadmap sync` and `spechatch version bump`, matching optional parameters on `spechatch_roadmap_sync` / `spechatch_version` MCP tools, and an opt-in `changelog_drift` check in `spechatch verify` lets teams keep `CHANGELOG.md` deterministically synchronized with zero breaking changes for repos that manage changelogs manually.

## 2. Scope & Non-Goals

### In Scope
- **Config (`src/spechatch/config.py`, `spechatch.project.yml`, `docs/project-config-reference.md`):**
  - Add `paths.changelog_file: str = "CHANGELOG.md"` (under `PathsConfig`).
  - Add `changelog: ChangelogConfig` with `auto_sync: bool = False` (opt-in default `false`).
  - Sync new config fields to `spechatch.project.yml` (dogfooding `LL-0001`) and `docs/project-config-reference.md`.
- **Shared Sync Helper (`src/spechatch/changelog.py`):**
  - Add `sync_changelog(config, cwd, *, dry_run=False)` returning structured `ChangelogSyncResult(path, changed, release_count, dry_run)` that renders via `build_changelog()` + `render_changelog_markdown()`, compares against existing file content with CRLF normalization (`\r\n` → `\n`), and writes only when `changed and not dry_run`.
- **CLI Integration (`src/spechatch/cli.py`, `src/spechatch/manpage.py`, `docs/cli-reference.md`):**
  - Add mutually exclusive `--changelog` / `--no-changelog` flags to `spechatch roadmap sync` and `spechatch version bump`.
  - Precedence: `--changelog` forces sync, `--no-changelog` skips sync, omitted defers to `config.changelog.auto_sync`.
  - Honor `--dry-run` (never write `CHANGELOG.md`; report whether it would change).
- **MCP Integration (`src/spechatch/mcp_server.py`):**
  - Add `changelog: bool | None = None` to `spechatch_roadmap_sync` and `spechatch_version` (keeping total MCP surface at 11 full / 5 core tools within `<= 18,500` / `<= 8,500` schema character budgets and `>= 20`-char Glama TDQS parameter descriptions).
  - Return `changelog_synced` / `changelog_changed` / `changelog_path` fields in tool JSON responses when active.
- **Verification Gate (`src/spechatch/verify.py`):**
  - When `config.changelog.auto_sync` is `True` (and `check_roadmap` / drift checks run), compare expected rendered `CHANGELOG.md` against the on-disk file (with CRLF normalization for Windows CI parity) and emit a `changelog_drift` finding with remediation (`spechatch changelog -o <changelog_file>`) when stale or missing.
- **Tests:** Cover all 4 ACs across `tests/test_changelog.py`, `tests/test_verify.py`, and `tests/test_mcp_server.py` (including MCP budget & Glama TDQS assertions).

### Out of Scope
- Changing the Keep a Changelog Markdown format or `spechatch changelog` standalone subcommand behavior.
- Turning `changelog.auto_sync` on by default for existing repositories.
- Adding a new MCP tool (must stay at 11 full / 5 core tools).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `changelog.auto_sync: true` in `spechatch.project.yml` (or `--changelog` passed to `spechatch roadmap sync` / `spechatch version bump` or `changelog=True` on `spechatch_roadmap_sync` / `spechatch_version`), **WHEN** the command runs, **THEN** `CHANGELOG.md` (or configured `paths.changelog_file`) is deterministically regenerated from completed versioned specs, while `--no-changelog` (or `changelog=False`) suppresses writing even when `changelog.auto_sync: true`.
- [x] **AC-2:** **GIVEN** `--dry-run` with `changelog.auto_sync: true` (or `--changelog`), **WHEN** `spechatch roadmap sync --dry-run` or `spechatch version bump --dry-run` (or their MCP counterparts) runs, **THEN** `CHANGELOG.md` is not modified on disk and the output/JSON reports whether `CHANGELOG.md` would change.
- [x] **AC-3:** **GIVEN** `changelog.auto_sync: false` (default) and no `--changelog` flag, **WHEN** `spechatch roadmap sync` or `spechatch version bump` runs, **THEN** `CHANGELOG.md` is untouched with zero breaking changes to existing repositories.
- [x] **AC-4:** **GIVEN** `changelog.auto_sync: true` and a missing or stale `CHANGELOG.md` (including CRLF vs LF line-ending normalization), **WHEN** `spechatch verify` runs, **THEN** it flags `changelog_drift` with remediation instructions (`spechatch changelog -o <changelog_file>`); when `CHANGELOG.md` is up to date (or `changelog.auto_sync: false`), zero `changelog_drift` findings are emitted.

## 4. Edge Cases, Empty States & Error Handling

- **Zero completed versioned specs:** `build_changelog()` renders the empty Keep a Changelog header cleanly; `sync_changelog()` writes or compares deterministically without crashing.
- **Non-spec chore bumps (e.g. brainstorm-only releases):** Since `build_changelog()` only includes completed specs with a `version:`, `sync_changelog()` is a deterministic no-op (`changed=False`) when no new versioned spec was completed.
- **Windows CRLF line endings (`HF-0029`):** Normalize `\r\n` → `\n` on both existing file contents and expected Markdown before equality comparison so Windows Git checkouts never emit false `changelog_drift`.
- **Path traversal safety:** Resolve `paths.changelog_file` cleanly relative to `cwd`; reject paths escaping the repository root if needed or follow `paths.roadmap_file` conventions.
- **MCP token budget guard (`000077`, `000094`, `HF-0016`):** Keep parameter descriptions concise (`>= 20` chars) so total full-profile schema remains `<= 18,500` chars.

## 5. Clarifications / Open Questions

- None — all requirements, flag precedence (`--changelog` / `--no-changelog` > `config.changelog.auto_sync`), dry-run behavior, and CRLF handling are specified cleanly.

## Origin

> Promoted from `NTH-0005` ([specs/nice-to-have/NTH-0005-opt-in-automatic-changelog-md-sync-on-roadmap-sync-and-versi.md](specs/nice-to-have/NTH-0005-opt-in-automatic-changelog-md-sync-on-roadmap-sync-and-versi.md)) on 2026-12-29 12:37.
