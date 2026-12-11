---
id: BUG-0010
kind: bugfix
title: Resolve CodeQL alerts for CI permissions, URL parsing in webhook tests, and secret env-var output
status: done
version: 0.71.5
authors:
  - ctasca
created: '2026-12-11 13:32'
updated: '2026-12-11 13:38'
files:
  - .github/workflows/ci.yml
  - src/spechatch/cli.py
  - tests/test_junit_ingest_and_webhooks.py
tests:
  required: true
  files:
    - tests/test_ci_and_packaging.py
    - tests/test_cli_secret.py
    - tests/test_junit_ingest_and_webhooks.py
---

# BUG-0010 — Resolve CodeQL Alerts for CI Permissions, URL Parsing in Webhook Tests, and Secret Env-Var Output

## 1. Bug Summary & Reproduction Steps

GitHub CodeQL flagged 6 actionable alerts on `main`:
- **#1 & #2 (`Medium`):** `.github/workflows/ci.yml` jobs missing explicit `permissions:` block (`actions/missing-workflow-permissions`).
- **#4 & #5 (`High`, Test):** `tests/test_junit_ingest_and_webhooks.py` lines 59 and 319 using `url.startswith("http://incubator.test")` (`py/incomplete-url-substring-sanitization`).
- **#9 & #10 (`High`):** `src/spechatch/cli.py` `secret put`/`edit` and `secret delete` printing `norm_key` (`py/clear-text-logging-sensitive-data` false taint from `put_secret(..., value)` and variable name `*_key`).

## 2. Root Cause

1. `.github/workflows/ci.yml` relied on default `GITHUB_TOKEN` permissions rather than explicit least-privilege `contents: read`.
2. `_fake_urlopen` in `tests/test_junit_ingest_and_webhooks.py` matched the test Incubator origin with `str.startswith()` rather than parsing `scheme` and `hostname`.
3. `_cmd_secret` printed the return value `norm_key` from `put_secret(args.key, value, ...)` / `delete_secret(...)`, causing CodeQL to taint the printed env-var name as sensitive secret data.

## 3. Proposed Fix

1. Add explicit `permissions: contents: read` at the top of `.github/workflows/ci.yml`.
2. Parse outbound URLs with `urllib.parse.urlparse(url)` and check `parsed.scheme == "http" and parsed.hostname == "incubator.test"` in `tests/test_junit_ingest_and_webhooks.py`.
3. Compute the normalized env-var name via `normalize_secret_key(args.key, secret_prefix=secret_prefix)` (decoupled from the secret `value`) into `env_var_name` before printing confirmation in `src/spechatch/cli.py`.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** `.github/workflows/ci.yml`, **WHEN** inspected, **THEN** it declares explicit `permissions: contents: read` at the workflow level.
- [x] **AC-2:** **GIVEN** `tests/test_junit_ingest_and_webhooks.py`, **WHEN** `_fake_urlopen` routes requests, **THEN** it validates `urllib.parse.urlparse(url)` `scheme == "http"` and `hostname == "incubator.test"` instead of `startswith()`.
- [x] **AC-3:** **GIVEN** `spechatch secret put`, `edit`, and `delete` in `src/spechatch/cli.py`, **WHEN** executed, **THEN** they print only the normalized env-var name (`env_var_name`) derived independently from the secret value, and `make check` passes with 0 issues.
