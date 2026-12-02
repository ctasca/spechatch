---
id: '000039'
kind: spec
title: Multi-OS GitHub Actions CI, Release Workflow, and OSS Metadata
status: done
version: 0.38.0
authors:
- ctasca
created: '2026-12-01 15:27'
updated: '2026-12-01 15:38'
files:
  - LICENSE
  - pyproject.toml
  - .github/workflows/ci.yml
  - .github/workflows/release.yml
  - README.md
tests:
  required: true
  files:
    - tests/test_ci_and_packaging.py
---

# 000039 — Multi-OS GitHub Actions CI, Release Workflow, and OSS Metadata

## 1. Intent & Problem

Before publishing `spechatch` publicly on GitHub, the repository needs:
1. Automated multi-OS CI (`.github/workflows/ci.yml`) running `ruff`, `mypy`, `pytest`, `spechatch verify`, wheel builds, and PowerShell completion syntax validation across `ubuntu-latest`, `macos-latest`, and `windows-latest`.
2. A tag-triggered GitHub Release workflow (`.github/workflows/release.yml`) that verifies the tree, builds wheel/sdist artifacts (`uv build`), and publishes a GitHub Release with attached distributions.
3. Production-ready OSS package metadata: an MIT `LICENSE` file, real package description, `[project.urls]` (`spechatch.dev`, GitHub repository/issues), PyPI classifiers, and removal of placeholder metadata (`Add your description here`, `[EMAIL_ADDRESS]`) in `pyproject.toml`.

## 2. Scope & Non-Goals

### In Scope
- Add MIT `LICENSE` file at repository root.
- Update `pyproject.toml`: real description, `license = "MIT"`, `authors = [{ name = "Carlo Tasca" }]`, `keywords`, `classifiers`, and `[project.urls]` (`Homepage`, `Repository`, `Issues`, `Documentation`).
- Add `.github/workflows/ci.yml` covering `ubuntu-latest`, `macos-latest`, and `windows-latest` (including `pwsh` PowerShell completion syntax check on Windows and `uv build` wheel smoke check on Linux).
- Add `.github/workflows/release.yml` triggered on `v*.*.*` tags to verify, build `dist/*`, and publish a GitHub Release.
- Add CI status and MIT License badges to `README.md`.
- Add `tests/test_ci_and_packaging.py` validating `LICENSE`, `pyproject.toml`, and both workflow YAML files.

### Out of Scope
- `spechatch changelog` CLI command (tracked as a separate follow-up spec).
- Automated PyPI Trusted Publishing upload (can be enabled in `release.yml` once the PyPI project is registered).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the repository root, **WHEN** inspecting `LICENSE`, **THEN** a valid MIT License file exists with copyright `2026 Carlo Tasca`.
- [x] **AC-2:** **GIVEN** `pyproject.toml`, **WHEN** parsed with `tomllib`, **THEN** it contains no placeholder strings (`Add your description here`, `[EMAIL_ADDRESS]`), declares `license = "MIT"`, omits author email, and includes `keywords`, `classifiers`, and `[project.urls]` pointing to `https://spechatch.dev` and `https://github.com/ctasca/spechatch`.
- [x] **AC-3:** **GIVEN** `.github/workflows/ci.yml`, **WHEN** parsed as YAML, **THEN** it triggers on `push` and `pull_request` for `main` and `develop`, runs across `ubuntu-latest`, `macos-latest`, and `windows-latest`, and executes `ruff check`, `ruff format --check`, `mypy`, `pytest`, `spechatch verify`, `pwsh` completion syntax check on Windows, and `uv build` on Linux.
- [x] **AC-4:** **GIVEN** `.github/workflows/release.yml`, **WHEN** parsed as YAML, **THEN** it triggers on `v*.*.*` tags, runs full quality gates + `spechatch verify`, builds `dist/*` with `uv build`, and publishes a GitHub Release with attached artifacts.
- [x] **AC-5:** **GIVEN** `README.md` and `tests/test_ci_and_packaging.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** CI/License badges are present and all tests, lint, typecheck, and verification checks pass with 0 issues.
