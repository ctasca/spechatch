---
id: '000040'
kind: spec
title: Changelog Generator (spechatch changelog) and Node 24 CI Actions Upgrade
status: done
version: 0.39.0
authors:
- ctasca
created: '2026-12-01 15:58'
updated: '2026-12-01 16:05'
files:
  - src/spechatch/changelog.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - .github/workflows/ci.yml
  - .github/workflows/release.yml
  - README.md
  - CHANGELOG.md
tests:
  required: true
  files:
    - tests/test_changelog.py
    - tests/test_ci_and_packaging.py
---

# 000040 — Changelog Generator (`spechatch changelog`) and Node 24 CI Actions Upgrade

## 1. Intent & Problem

1. **Automated Changelog Generation**: Teams using `spechatch` already maintain structured spec frontmatter (`id`, `kind`, `title`, `status`, `version`, `updated`, `created`) across every feature, epic, bugfix, and hotfix. Maintaining `CHANGELOG.md` and GitHub Release notes by hand duplicates that work and drifts over time. `spechatch changelog` deterministically renders Keep a Changelog Markdown (or JSON) directly from the repository's specs.
2. **Node 24-Native GitHub Actions**: GitHub Actions runners are deprecating Node 20 and forcing older actions (`actions/checkout@v4`, `astral-sh/setup-uv@v5`, `softprops/action-gh-release@v2`) onto Node 24 with deprecation warnings. Upgrading to `actions/checkout@v7`, `astral-sh/setup-uv@v10`, and `softprops/action-gh-release@v3` eliminates those warnings across `.github/workflows/ci.yml` and `.github/workflows/release.yml`.

## 2. Scope & Non-Goals

### In Scope
- New module `src/spechatch/changelog.py`:
  - `ChangelogEntry`, `ChangelogRelease`, `ChangelogReport` dataclasses.
  - Proper SemVer version sorting (descending: `0.39.0 > 0.10.0 > 0.9.0`, with pre-release handling).
  - Grouping completed specs (`status` in `complete` category, default `done`) by `version`, with release date derived from the latest `updated` (or `created`) YYYY-MM-DD date in each version group.
  - Subsections per release following Keep a Changelog conventions:
    - `### Features` (`spec`, `epic`)
    - `### Bug Fixes` (`bugfix`, `hotfix`)
    - `### Other` (any other `complete` spec kind)
  - Optional `[Unreleased]` section (`--include-unreleased`) for non-complete/non-closed specs (`draft`, `in_progress`, `approved`, etc.).
  - Single-version filtering (`--version VER`) for release notes generation (exits `1` if version not found).
  - Markdown rendering (with relative links to spec files) and JSON serialization (`--json`).
  - Optional file output (`--output PATH` / `-o PATH`, writing UTF-8 with `\n` line endings).
- CLI integration in `src/spechatch/cli.py`:
  - `spechatch changelog [--version VER] [--output PATH | -o PATH] [--include-unreleased] [--json]`
  - Registered in `LOCAL_COMMANDS`, `COMMAND_DOCS` (`src/spechatch/manpage.py`), and `README.md`.
- Generate `CHANGELOG.md` at the repository root using `spechatch changelog -o CHANGELOG.md`.
- Upgrade GitHub Actions in `.github/workflows/ci.yml` and `.github/workflows/release.yml` to Node 24-native major tags (`actions/checkout@v7`, `astral-sh/setup-uv@v10`, `softprops/action-gh-release@v3`).
- Automated unit tests in `tests/test_changelog.py` and workflow assertions in `tests/test_ci_and_packaging.py`.

### Out of Scope
- Scraping git commit logs (specs are the single source of truth).
- Auto-committing `CHANGELOG.md` from `bump_semver_version.py`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repository with multiple `done` specs across versions including `0.9.0` and `0.10.0`, **WHEN** `spechatch changelog` runs, **THEN** releases are ordered by SemVer descending (`0.10.0` before `0.9.0`) and entries are grouped into `### Features` (`spec`/`epic`) and `### Bug Fixes` (`bugfix`/`hotfix`) with relative Markdown links.
- [x] **AC-2:** **GIVEN** `spechatch changelog --version <ver>`, **WHEN** `<ver>` exists in completed specs, **THEN** only that version's release section is rendered (and when `<ver>` does not exist, it exits `1` with an error on stderr).
- [x] **AC-3:** **GIVEN** `spechatch changelog --include-unreleased`, **WHEN** active non-done specs exist, **THEN** an `## [Unreleased]` section appears at the top containing those specs; without the flag, unreleased specs are omitted.
- [x] **AC-4:** **GIVEN** `spechatch changelog --output CHANGELOG.md` and `spechatch changelog --json`, **WHEN** executed, **THEN** `--output` writes deterministic UTF-8 `\n` Markdown to the target file and `--json` prints valid structured JSON with `versions` and `unreleased`.
- [x] **AC-5:** **GIVEN** `.github/workflows/ci.yml` and `.github/workflows/release.yml`, **WHEN** parsed as YAML, **THEN** all actions use Node 24-native versions (`actions/checkout@v7`, `astral-sh/setup-uv@v10`, `softprops/action-gh-release@v3`), and `make check` + `spechatch verify` pass with 0 issues.
