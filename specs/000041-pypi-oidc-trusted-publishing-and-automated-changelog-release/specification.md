---
id: '000041'
kind: spec
title: PyPI OIDC Trusted Publishing and Automated Changelog Release Notes
status: done
version: 0.40.0
authors:
- ctasca
created: '2026-12-01 16:40'
updated: '2026-12-01 16:43'
files:
  - .github/workflows/release.yml
tests:
  required: true
  files:
    - tests/test_ci_and_packaging.py
---

# 000041 — PyPI OIDC Trusted Publishing and Automated Changelog Release Notes

## 1. Intent & Problem

Currently `.github/workflows/release.yml` builds wheel/sdist artifacts and attaches them to a GitHub Release, but does not publish to PyPI or populate release notes from `spechatch changelog`. To enable one-step `uv tool install spechatch` / `pip install spechatch` releases without long-lived API tokens, `release.yml` should use PyPI's recommended least-privilege multi-job OIDC Trusted Publishing workflow (`build` → `publish-pypi` → `github-release`) and generate release notes directly via `spechatch changelog --version`.

## 2. Scope & Non-Goals

### In Scope
- Refactor `.github/workflows/release.yml` into three least-privilege jobs triggered strictly on `v*.*.*` tags:
  1. `build`: verifies `GITHUB_REF_NAME` matches `pyproject.toml` `project.version`, runs `ruff`, `mypy`, `pytest`, `spechatch verify`, generates `release-notes.md` via `spechatch changelog --version`, builds `dist/*` via `uv build`, and uploads artifacts (`actions/upload-artifact@v7.0.2`).
  2. `publish-pypi` (`needs: build`): bound to GitHub Environment `pypi` with `permissions: id-token: write`, downloads `dist/*` (`actions/download-artifact@v8.0.2`), and publishes via `uv publish` (native OIDC Trusted Publishing).
  3. `github-release` (`needs: [build, publish-pypi]`): `permissions: contents: write`, downloads `dist/*` and `release-notes.md`, and publishes the GitHub Release via `softprops/action-gh-release@v3` with `body_path: release-notes.md` and `files: dist/*`.
- Update `tests/test_ci_and_packaging.py` to validate the multi-job structure, `environment.name == "pypi"`, `id-token: write`, `uv publish`, `spechatch changelog`, and Node 24-native action pins.

### Out of Scope
- Publishing to TestPyPI on non-tag pushes.
- Adding a PyPI badge to `README.md` before the first PyPI release is live (avoids a 404 badge).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `.github/workflows/release.yml`, **WHEN** parsed as YAML, **THEN** it triggers strictly on `push.tags: ["v*.*.*"]` and defines three jobs: `build`, `publish-pypi` (`needs: build`), and `github-release` (`needs: [build, publish-pypi]`).
- [x] **AC-2:** **GIVEN** the `build` job in `release.yml`, **WHEN** inspecting its steps, **THEN** it verifies tag-to-`pyproject.toml` version parity, runs `ruff`, `mypy`, `pytest`, `spechatch verify`, `spechatch changelog --version`, `uv build`, and uploads artifacts with `actions/upload-artifact@v7.0.2`.
- [x] **AC-3:** **GIVEN** the `publish-pypi` job in `release.yml`, **WHEN** inspecting its permissions and steps, **THEN** it declares `environment.name: pypi`, `permissions.id-token: write`, downloads `dist/*` with `actions/download-artifact@v8.0.2`, and runs `uv publish`.
- [x] **AC-4:** **GIVEN** the `github-release` job in `release.yml`, **WHEN** inspecting its permissions and steps, **THEN** it declares `permissions.contents: write` and publishes `dist/*` with `body_path: release-notes.md` using `softprops/action-gh-release@v3`.
- [x] **AC-5:** **GIVEN** `tests/test_ci_and_packaging.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks pass with 0 issues.
