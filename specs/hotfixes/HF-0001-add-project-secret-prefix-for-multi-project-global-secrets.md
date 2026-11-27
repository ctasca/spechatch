---
id: HF-0001
kind: hotfix
title: Add project secret_prefix for multi-project global secrets
status: done
version: "0.6.1"
authors:
  - carlo.tasca
created: "2026-11-27 15:54"
updated: "2026-11-27 15:56"
tests:
  required: true
  pytest:
    - tests/test_secrets.py
    - tests/test_settings.py
    - tests/test_cli_secret.py
    - tests/test_config.py
---

# HF-0001 — Add project secret_prefix for multi-project global secrets

## 1. Incident Summary & Impact

When a developer works across multiple projects sharing `~/.config/spechatch/.env`, a single global `SPECHATCH_API_KEY` / `SPECHATCH_URL` cannot distinguish project-specific API keys or incubator URLs without forcing per-repo `.spechatch/.env` duplication.

## 2. Root Cause & Immediate Fix

- Added `secret_prefix` to `ProjectConfig` in `spechatch.project.yml` (auto-defaulted from `project` uppercased/sanitized on `spechatch init`, e.g. `normify` → `NORMIFY`).
- Namespaced project secrets as `SPECHATCH_<SECRET_PREFIX>_<KEY>` (avoiding any clash with the target repo's own `NORMIFY_*` env vars), while falling back cleanly to shared `SPECHATCH_<KEY>` when no project-specific override is set.
- Updated `spechatch secret put|edit|get|delete` to auto-use `secret_prefix` from `spechatch.project.yml` (with `--shared` to target the shared fallback keys).
- Updated `load_settings(..., secret_prefix=...)` to load `SPECHATCH_<PREFIX>_*` overrides via `pydantic-settings` without raw `os.getenv`.

## 3. Verification & Regression Test

- [x] **AC-1:** WHEN `spechatch init --project normify` runs, THE SYSTEM SHALL populate `secret_prefix: NORMIFY` in `spechatch.project.yml`.
- [x] **AC-2:** WHEN `spechatch secret put API_KEY <val>` runs inside a repo with `secret_prefix: NORMIFY`, THE SYSTEM SHALL store `SPECHATCH_NORMIFY_API_KEY`, while `--shared` stores `SPECHATCH_API_KEY`.
- [x] **AC-3:** WHEN `load_settings(..., secret_prefix="NORMIFY")` or `get_secret(..., secret_prefix="NORMIFY")` runs, THE SYSTEM SHALL resolve `SPECHATCH_NORMIFY_*` first and fall back to shared `SPECHATCH_*`.
