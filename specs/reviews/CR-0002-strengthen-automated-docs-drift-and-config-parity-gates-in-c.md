---
id: CR-0002
kind: code-review
title: Strengthen Automated Docs-Drift and Config-Parity Gates in CI
status: draft
created: 2026-12-29 11:59
updated: 2026-12-29 11:59
scope:
  - tests/test_readme_docs.py
  - docs/cli-reference.md
  - docs/project-config-reference.md
  - .env.example
  - .gitignore
  - spechatch.project.yml
tests:
  required: true
  paths:
    - tests/test_readme_docs.py
---

# CR-0002 — Strengthen Automated Docs-Drift and Config-Parity Gates in CI

## 1. Spec / Branch Under Review

- **Target suite & docs:** `tests/test_readme_docs.py`, `docs/cli-reference.md`, `docs/project-config-reference.md`, `.env.example`, `spechatch.project.yml`, and `.gitignore` (reviewed on `develop` at `v0.134.6`).
- **Context:** `tests/test_readme_docs.py` already guards top-level CLI command presence, `SpechatchSettings` env var names, and `ProjectConfig` field names, but several real drift incidents (`LL-0001`, `LL-0002`, `BUG-0021`) showed gaps where defaults, nested CLI flags, dogfooding config sections, and `.gitignore` skill whitelists can silently diverge in CI.

## 2. Findings

- [ ] **Finding 1 (medium — `docs/cli-reference.md` exact-output drift):** `test_cli_reference_documents_all_cli_commands()` checks top-level subcommand names, but does not assert that `docs/cli-reference.md` matches `render_markdown_reference()` byte-for-byte (or covers all nested subcommands/flags such as `git pr`, `estimate calibrate`, `retro --since`), allowing flag/help docs to drift after CLI edits.
- [ ] **Finding 2 (medium — `ProjectConfig` dogfooding & default-value parity, `LL-0001` / `BUG-0021`):** `tests/test_readme_docs.py` verifies field *names* in `docs/project-config-reference.md`, but does not enforce that (a) `spechatch.project.yml` declares every top-level `ProjectConfig` section (preventing `LL-0001` regressions) and (b) security-critical defaults like `_default_sandbox_deny_read()` stay in sync across `src/spechatch/config.py`, `src/spechatch/security_audit.py`, `spechatch.project.yml`, and `docs/project-config-reference.md`.
- [ ] **Finding 3 (low — bundled core skill `.gitignore` whitelist guard, `LL-0002`):** Adding a new core skill to `SKILL_CATALOG` can leave `.agents/skills/<name>/SKILL.md` silently untracked if `!.agents/skills/<name>/` is forgotten in `.gitignore`. An automated CI test should verify every bundled core skill enabled in `spechatch.project.yml` is whitelisted in `.gitignore` and tracked by Git.
- [ ] **Finding 4 (info — `SpechatchSettings` default & description parity):** Verify every `SPECHATCH_*` variable in `SpechatchSettings` appears in both `.env.example` and `docs/project-config-reference.md` with no stale/removed `SPECHATCH_*` keys left behind in `.env.example`.

## 3. Verification & Acceptance Criteria

- [ ] **AC-1:** **GIVEN** `src/spechatch/manpage.py` and `docs/cli-reference.md`, **WHEN** `tests/test_readme_docs.py` runs in CI, **THEN** it fails if `docs/cli-reference.md` drifts from `render_markdown_reference()` or omits any registered CLI subcommand/flag.
- [ ] **AC-2:** **GIVEN** `ProjectConfig` in `src/spechatch/config.py`, `spechatch.project.yml`, `src/spechatch/security_audit.py`, and `docs/project-config-reference.md`, **WHEN** `tests/test_readme_docs.py` runs, **THEN** it verifies every top-level `ProjectConfig` section exists in `spechatch.project.yml` and default `sandbox.deny_read` entries stay aligned across code, config, and docs.
- [ ] **AC-3:** **GIVEN** `SKILL_CATALOG`, `spechatch.project.yml`, and `.gitignore`, **WHEN** `tests/test_readme_docs.py` runs, **THEN** it verifies every enabled bundled skill in `spechatch.project.yml` is whitelisted in `.gitignore` (enforcing `LL-0002`) and no orphaned/removed `SPECHATCH_*` keys remain in `.env.example`.

## 4. Verdict

`accept-with-follow-ups` — existing `tests/test_readme_docs.py` provides a solid baseline, and adding these 4 targeted parity assertions will close the exact drift gaps observed in `LL-0001`, `LL-0002`, and `BUG-0021` with zero runtime overhead.
