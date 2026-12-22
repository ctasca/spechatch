---
id: '000126'
kind: spec
title: OpenSSF Scorecard, Supply-Chain Hardening, and Governance Files
status: done
version: 0.115.0
created: 2026-12-22 16:32
updated: '2026-12-22 16:40'
tests:
  required: true
  files:
  - tests/test_supply_chain_and_governance.py
  - tests/test_readme_docs.py
---

# 000126 — OpenSSF Scorecard, Supply-Chain Hardening, and Governance Files

## 1. Intent & Problem

An external OpenSSF Scorecard (`5.3/10`) and `inspect.software` (`75/100`) evaluation of `ctasca/spechatch` identified specific, actionable supply-chain, SAST, governance, and AI-readiness gaps:
- **`Pinned-Dependencies` (`0/10`):** GitHub Actions in `.github/workflows/ci.yml` and `.github/workflows/release.yml` use mutable version tags (`@v7`, `@v3`), and `Dockerfile` uses an unpinned `python:3.11-slim` base image and `pip install uv`.
- **`SAST` (`0/10`):** No explicit `.github/workflows/codeql.yml` workflow is present in the repository.
- **`Signed-Releases` (`0/10`) & `Packaging` (`n/a`):** Releases lack SLSA build provenance attestations (`actions/attest-build-provenance`) and use `uv publish` instead of the Scorecard-recognized `pypa/gh-action-pypi-publish`.
- **`CII-Best-Practices` (`0/10`):** The newly earned OpenSSF Best Practices badge (`18542`) is not yet displayed in `README.md`.
- **Governance & AI Readiness:** The repository root lacks standard `AGENTS.md`, `GOVERNANCE.md`, `SUPPORT.md`, and `.github/CODEOWNERS` files.

## 2. Scope & Non-Goals

### In Scope
- Pin every `uses:` step in `.github/workflows/ci.yml`, `.github/workflows/release.yml`, and `.github/workflows/codeql.yml` to its exact 40-character commit SHA (with trailing `# <tag>` comment).
- Pin `Dockerfile` base image (`python:3.11-slim@sha256:...`) and pin `uv` install to an exact version (`pip install --no-cache-dir "uv==0.10.4"`, preserving zero `ghcr.io` dependency for Cloud Build/Cloud Run).
- Add `.github/workflows/codeql.yml` (least-privilege `permissions:`, SHA-pinned `actions/checkout` and `github/codeql-action`) analyzing `python` and `javascript-typescript`.
- Update `.github/workflows/release.yml` to:
  - Generate SLSA build provenance attestations via `actions/attest-build-provenance` (SHA-pinned, `attestations: write` + `id-token: write`).
  - Publish to PyPI via SHA-pinned `pypa/gh-action-pypi-publish` (OIDC Trusted Publishing).
- Add the OpenSSF Best Practices badge (`[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/18542/badge)](https://www.bestpractices.dev/projects/18542)`) to `README.md`.
- Add repository governance and AI-readiness files: `AGENTS.md`, `GOVERNANCE.md`, `SUPPORT.md`, and `.github/CODEOWNERS`.
- Add automated regression tests in `tests/test_supply_chain_and_governance.py` enforcing SHA-pinned workflows, digest-pinned `Dockerfile`, CodeQL workflow validity, release provenance/packaging steps, OpenSSF badge presence, and governance files.

### Out of Scope
- Changing GitHub repository settings via API (e.g., migrating to a GitHub Organization or toggling GitHub Default vs. Advanced CodeQL setup — documented as manual follow-up for the maintainer).
- Adding runtime fuzzing infrastructure (OSS-Fuzz / ClusterFuzzLite).
- Modifying application runtime code under `src/spechatch/`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** all workflow YAML files under `.github/workflows/` (`ci.yml`, `release.yml`, `codeql.yml`), **WHEN** audited by the test suite, **THEN** every `uses:` reference is pinned to a 40-character lowercase hexadecimal commit SHA (never a mutable tag or branch ref), every workflow declares least-privilege `permissions:`, and all YAML files parse cleanly.
- [x] **AC-2:** **GIVEN** `Dockerfile` at the repository root, **WHEN** audited by the test suite, **THEN** every `FROM` image reference is pinned by `@sha256:<64-hex>` digest and `uv` is installed at an exact pinned version (`pip install --no-cache-dir "uv==..."`) with no `ghcr.io` dependency.
- [x] **AC-3:** **GIVEN** `.github/workflows/codeql.yml` and `.github/workflows/release.yml`, **WHEN** parsed by the test suite, **THEN** `codeql.yml` runs `github/codeql-action/init` and `github/codeql-action/analyze` for `python` and `javascript-typescript`, and `release.yml` runs `actions/attest-build-provenance` on `dist/*` and `pypa/gh-action-pypi-publish` with OIDC `id-token: write`.
- [x] **AC-4:** **GIVEN** `README.md` and repository root governance/AI-readiness files, **WHEN** verified by the test suite, **THEN** `README.md` displays the OpenSSF Best Practices badge (`https://www.bestpractices.dev/projects/18542/badge`), and `AGENTS.md`, `GOVERNANCE.md`, `SUPPORT.md`, and `.github/CODEOWNERS` all exist and are non-empty.

## 4. Edge Cases, Empty States & Error Handling

- **Annotated Git tags vs. commit SHAs:** All GitHub Action SHAs are dereferenced commit SHAs (not tag object SHAs), ensuring GitHub Actions runners resolve every `uses:` cleanly.
- **CodeQL Default vs. Advanced Setup conflict:** Adding `.github/workflows/codeql.yml` requires disabling GitHub's "Default setup" for CodeQL in repository Settings → Code security so GitHub does not reject the workflow; this is noted clearly for the maintainer.
- **Existing `test_readme_docs.py` integrity:** Updating `README.md` preserves all existing required badges, PyPI-safe GitHub links, and `version-<ver>` badge format.

## 5. Clarifications / Open Questions

- None. All commit SHAs, Docker image digests, workflow permissions, badge URL (`18542`), and governance files are fully specified.
