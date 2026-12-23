---
id: '000128'
kind: spec
title: Add SHA-Pinned OpenSSF Scorecard GitHub Actions Workflow
status: done
version: 0.117.0
created: 2026-12-23 12:45
updated: '2026-12-23 12:51'
tests:
  required: true
  files:
    - tests/test_supply_chain_and_governance.py
---

# 000128 — Add SHA-Pinned OpenSSF Scorecard GitHub Actions Workflow

## 1. Intent & Problem

Without an in-repo OpenSSF Scorecard GitHub Actions workflow, `api.scorecard.dev` (and downstream evaluators such as `inspect.software`) only re-scan `ctasca/spechatch` on a periodic batch schedule (often 1–2 weeks behind new releases), and Scorecard findings are not surfaced in GitHub's **Security → Code scanning** tab.

Adding a SHA-pinned `.github/workflows/scorecard.yml` running `ossf/scorecard-action` with `publish_results: true` and SARIF upload ensures fresh OpenSSF Scorecard results are published automatically on every push to `main`, on branch-protection rule changes, and on a weekly schedule — with zero impact on PR CI latency.

## 2. Scope & Non-Goals

### In Scope
- Add `.github/workflows/scorecard.yml` with least-privilege permissions (`permissions: read-all` at top level, job-level `security-events: write`, `id-token: write`, `contents: read`), triggering on `branch_protection_rule`, `schedule`, `push` to `[main]`, and `workflow_dispatch`.
- Pin all `uses:` steps to 40-character dereferenced commit SHAs (`actions/checkout`, `ossf/scorecard-action@4eaacf0543bb3f2c246792bd56e8cdeffafb205a # v2.4.3`, and `github/codeql-action/upload-sarif`).
- Enable `publish_results: true` and upload `results.sarif` via `github/codeql-action/upload-sarif` (`always()`).
- Extend `tests/test_supply_chain_and_governance.py` to assert `scorecard.yml` exists, pins all actions by 40-char SHA, declares least-privilege permissions, sets `publish_results: true`, and uploads SARIF.

### Out of Scope
- Changing GitHub repository branch protection settings via API.
- Adding new runtime dependencies or modifying `src/spechatch/`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `.github/workflows/scorecard.yml` in the repository, **WHEN** parsed by `tests/test_supply_chain_and_governance.py`, **THEN** every `uses:` reference is pinned to a 40-character lowercase hexadecimal commit SHA and top-level/job `permissions:` follow least-privilege (`id-token: write`, `security-events: write`, `contents: read`).
- [x] **AC-2:** **GIVEN** `.github/workflows/scorecard.yml`, **WHEN** inspected for Scorecard execution and publishing, **THEN** it triggers on `push` to `main`, `branch_protection_rule`, `schedule`, and `workflow_dispatch`, runs `ossf/scorecard-action` with `publish_results: true` and `results_format: sarif`, and uploads `results.sarif` via `github/codeql-action/upload-sarif`.
- [x] **AC-3:** **GIVEN** the updated repository, **WHEN** `spechatch_security(mode="audit")`, `make lint`, `make typecheck`, and `spechatch_test_run` execute, **THEN** all checks pass with zero security, lint, type, or test failures.

## 4. Edge Cases, Empty States & Error Handling

- **Checkout token hygiene:** `actions/checkout` must set `persist-credentials: false` (required by OpenSSF Scorecard `Token-Permissions` best practices).
- **Dereferenced commit SHA:** `ossf/scorecard-action` must reference the underlying commit SHA (`4eaacf0543bb3f2c246792bd56e8cdeffafb205a`), never an annotated tag object SHA, so OIDC result publishing to `api.scorecard.dev` succeeds.
- **Zero PR overhead:** Workflow does not trigger on `pull_request` or `develop` pushes, keeping feature/PR CI fast.

## 5. Clarifications / Open Questions

- None. All commit SHAs, triggers, permissions, and SARIF upload settings are fully specified.
