---
id: '000050'
kind: spec
title: GitHub Actions CI Workflow Scaffolder and PR Summary Reporter (spechatch ci init & summary)
status: done
version: 0.49.0
authors:
- ctasca
created: '2026-12-03 12:09'
updated: '2026-12-03 13:28'
files:
  - src/spechatch/ci_init.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - README.md
  - docs/getting-started.md
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_ci_init_and_summary.py
---

# 000050 — GitHub Actions CI Workflow Scaffolder and PR Summary Reporter (`spechatch ci init` & `summary`)

## 1. Intent & Problem

Teams adopting `spechatch` want a one-command way to bring spec verification, test-health attribution, and crisp PR summary comments into GitHub Actions without hand-authoring YAML or trusting opaque third-party Actions.

Adding `spechatch ci init` (scaffolding `.github/workflows/spechatch-verify.yml` straight from the installed PyPI wheel) and `spechatch ci summary` (generating an idempotent Markdown or JSON PR report of verification status, touched specs, `AC-*` checkbox completion, and drift findings) integrates `spechatch` into any team's PR review loop in under a minute.

## 2. Scope & Non-Goals

### In Scope
- New module `src/spechatch/ci_init.py`:
  - `render_github_verify_workflow(...)` & `write_ci_workflow(...)`: scaffolds `.github/workflows/spechatch-verify.yml` (customizable via `--path`, `--branches`, `--python-version`, `--no-remote`, `--no-pr-comment`, `--force`, `--dry-run`) using least-privilege `permissions`, `actions/checkout@v7`, `astral-sh/setup-uv@v10.4.0`, and `actions/github-script@v7` to upsert a single idempotent PR comment (`<!-- spechatch-ci-summary -->`).
  - `build_ci_summary(...)` & `render_ci_summary_markdown(...)`: runs `verify_repository()` (including PR `changed_files` drift detection when `--base` is supplied), computes `AC-*` checkbox completion per touched spec, and outputs either clean GitHub-Flavored Markdown (`--markdown`, default) or structured JSON (`--json`), optionally writing to `-o/--output PATH`.
- CLI subcommands in `src/spechatch/cli.py` (added to `LOCAL_COMMANDS` in alphabetical order):
  - `spechatch ci init [--provider github] [--path PATH] [--branches CSV] [--python-version VER] [--no-remote] [--no-pr-comment] [--force] [--dry-run]`
  - `spechatch ci summary [--base REF] [--no-roadmap] [--markdown | --json] [-o/--output PATH]`
- Man-page & help registry (`COMMAND_DOCS["ci"]` in `src/spechatch/manpage.py`), `README.md`, `docs/getting-started.md`, and regenerated `docs/cli-reference.md`.
- Comprehensive unit tests in `tests/test_ci_init_and_summary.py`.

### Out of Scope
- Publishing a separate standalone GitHub Action repository (the workflow runs `spechatch` directly from PyPI / `uv`).
- GitLab CI / Bitbucket Pipelines templates (provider flag `--provider github` leaves room for future providers cleanly).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repository with `spechatch.project.yml`, **WHEN** `spechatch ci init` runs, **THEN** it writes a valid YAML workflow at `.github/workflows/spechatch-verify.yml` with least-privilege permissions, `spechatch verify`, `spechatch test run`, and idempotent PR commenting (`<!-- spechatch-ci-summary -->`), refusing to overwrite an existing file unless `--force` is passed.
- [x] **AC-2:** **GIVEN** `spechatch ci init --no-pr-comment --no-remote --branches main,develop --dry-run`, **WHEN** invoked, **THEN** it prints the rendered workflow without writing to disk, omits `pull-requests: write` and the PR comment step, omits `--remote` upload logic, and triggers on `main` and `develop`.
- [x] **AC-3:** **GIVEN** a workspace with specs and Acceptance Criteria checkboxes (`AC-*`), **WHEN** `spechatch ci summary` runs (with `--markdown` or `--json`, and optional `--base` / `-o`), **THEN** it reports pass/fail status, specs checked, touched specs with `AC` progress (`done/total`), and any verification/drift findings, exiting `0` when passed and `1` when failed.
- [x] **AC-4:** **GIVEN** `make check` and `spechatch verify`, **WHEN** executed, **THEN** all lint, typecheck, test, help/man parity, and verification checks pass with 0 issues.
