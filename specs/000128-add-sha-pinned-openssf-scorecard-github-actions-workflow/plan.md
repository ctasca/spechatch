# 000128 — Technical Plan

## 1. Architecture & Modules

- `.github/workflows/scorecard.yml`: Official OpenSSF Scorecard workflow adapted with 40-char commit-SHA pins matching `ci.yml` / `codeql.yml`, `persist-credentials: false`, `publish_results: true`, and `github/codeql-action/upload-sarif`.
- `tests/test_supply_chain_and_governance.py`: Include `scorecard.yml` in the required workflow set and add `test_openssf_scorecard_workflow_publishes_and_uploads_sarif()` verifying triggers, `persist-credentials: false`, `publish_results: true`, `id-token: write`, `security-events: write`, and `github/codeql-action/upload-sarif`.

## 2. Data Contracts & Dependencies

- Zero new Python dependencies or runtime changes.
- GitHub Actions SHA pins:
  - `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7`
  - `ossf/scorecard-action@4eaacf0543bb3f2c246792bd56e8cdeffafb205a # v2.4.3`
  - `github/codeql-action/upload-sarif@536ab0cf61cdc964bbc218ac93b5274e7c297b2c # v4`

## 3. Test Strategy

- `tests/test_supply_chain_and_governance.py`:
  - `test_github_workflows_pin_all_actions_by_commit_sha` (verifies `scorecard.yml` alongside `ci.yml`, `release.yml`, `codeql.yml`).
  - `test_openssf_scorecard_workflow_publishes_and_uploads_sarif` (covers `AC-1` & `AC-2`).
- `spechatch_security(mode="audit")`, `make lint`, `make typecheck`, and `spechatch_test_run` (covers `AC-3`).
