---
id: '000045'
kind: spec
title: Built-In Multi-Manifest Version Manager (spechatch version) with SemVer and CalVer
status: done
version: 0.44.0
authors:
- ctasca
created: '2026-12-02 11:47'
updated: '2026-12-02 11:55'
files:
  - src/spechatch/versioning.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - Makefile
  - README.md
tests:
  required: true
  files:
    - tests/test_versioning.py
---

# 000045 — Built-In Multi-Manifest Version Manager (`spechatch version`) with SemVer and CalVer

## 1. Intent & Problem

Every `spechatch` project uses version strings across `ROADMAP.md`, `CHANGELOG.md`, spec frontmatter, and release tags, yet previously `spechatch` shipped no built-in CLI command to inspect or bump project versions — forcing teams to write bespoke repo scripts (like `scripts/bump_semver_version.py`).

Adding a first-class `spechatch version` command (`show` and `bump`) gives Python, Node/TypeScript, Rust, and polyglot repos zero-config SemVer and CalVer version management out of the box.

## 2. Scope & Non-Goals

### In Scope
- New module `src/spechatch/versioning.py`:
  - `VersionError`, `VersionInfo`, `VersionBumpResult` dataclasses.
  - **Auto-detected project manifests** (plus optional repeatable `--file PATH` for monorepos):
    - `pyproject.toml` (strictly `[project] version = "..."`, plus `uv lock --offline` sync when `uv.lock` exists unless `--no-lock` is passed).
    - `package.json` (top-level `"version"`) and `package-lock.json` (top-level `"version"` and `packages[""].version`).
    - `Cargo.toml` (strictly `[package] version = "..."`).
    - `VERSION` (plain text `x.y.z\n`).
    - `README.md` (Shields.io `badge/version-<ver>-` badge, escaping `-` as `--` for pre-releases).
  - **SemVer (`--semver`, default)**:
    - `patch` (graduates pre-release `0.43.1-rc.1` → `0.43.1`, or increments `Z`), `minor`, `major`, explicit version (`1.2.3`, `1.0.0-rc.1`), and `--pre LABEL` (`rc`, `alpha`, `beta`).
  - **CalVer (`--calver`, `YYYY.MM.MICRO`)**:
    - Increments `MICRO` if current version matches today's `YYYY.MM.<n>`; otherwise starts `YYYY.MM.0`.
  - `--dry-run` (preview changes without writing) and `--json` (machine-readable output).
- CLI integration in `src/spechatch/cli.py`:
  - `spechatch version [show] [--file PATH] [--json]`
  - `spechatch version bump [TARGET] [--semver | --calver] [--pre LABEL] [--file PATH] [--dry-run] [--no-lock] [--json]`
  - Registered in `LOCAL_COMMANDS`, `COMMAND_DOCS` (`src/spechatch/manpage.py`), and `README.md`.
- Dogfood `spechatch version bump` in this repo's `Makefile` `bump-version` target.
- Comprehensive unit tests in `tests/test_versioning.py`.

### Out of Scope
- Automatically creating Git commits or tags (left to developer/CI workflow).
- Mutating spec frontmatter `version:` fields retroactively.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project with `pyproject.toml`, `package.json`, `Cargo.toml`, `VERSION`, or `README.md` badge, **WHEN** `spechatch version show [--json]` runs, **THEN** it detects and prints the current project version and discovered manifests.
- [x] **AC-2:** **GIVEN** a SemVer project at `0.43.0`, **WHEN** `spechatch version bump patch`, `minor`, `major`, `patch --pre rc`, or an explicit version runs, **THEN** all discovered manifests are synchronized to the computed SemVer string cleanly (and `patch` on `0.43.1-rc.1` graduates to `0.43.1`).
- [x] **AC-3:** **GIVEN** a project using `--calver`, **WHEN** `spechatch version bump --calver` runs on date `YYYY-MM-DD`, **THEN** it sets `YYYY.MM.0` when changing month (or coming from SemVer) and increments to `YYYY.MM.(N+1)` within the same month.
- [x] **AC-4:** **GIVEN** `--dry-run`, `--file PATH`, or `--json`, **WHEN** `spechatch version bump` runs, **THEN** `--dry-run` writes zero files, `--file` targets explicit monorepo manifests, and `--json` emits valid JSON with `previous`, `current`, `scheme`, and `updated_files`.
- [x] **AC-5:** **GIVEN** this repository's `Makefile` `bump-version` target, **WHEN** `make bump-version PART=...` runs, **THEN** it invokes `spechatch version bump` directly, and `make check` + `spechatch verify` pass with 0 issues.
