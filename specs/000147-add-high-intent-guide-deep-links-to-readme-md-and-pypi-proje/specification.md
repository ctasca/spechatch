---
id: '000147'
kind: spec
title: Add High-Intent Guide Deep Links to README.md and PyPI Project URLs
status: done
version: 0.134.5
created: 2026-12-28 14:18
updated: '2026-12-28 14:25'
scope:
  - README.md
  - pyproject.toml
  - tests/test_readme_and_pypi_links.py
tests:
  required: true
  paths:
    - tests/test_readme_and_pypi_links.py
---

# 000147 — Add High-Intent Guide Deep Links to README.md and PyPI Project URLs

## 1. Intent & Problem

Both `github.com/ctasca/spechatch` (`README.md`) and PyPI (`pyproject.toml` `[project.urls]` + rendered `README.md`) currently link only to the `spechatch.dev` homepage and GitHub markdown files under `docs/`. High-intent entry-point guides on `spechatch.dev` — such as tool comparisons, multi-IDE rule syncing, drift prevention, and Planning Poker / retrospectives — receive no direct deep links from GitHub or PyPI.

Adding direct, descriptive deep links in `README.md` and `pyproject.toml` `[project.urls]` improves developer discoverability on GitHub and PyPI while passing high-trust referral and SEO signals directly to SpecHatch's strongest entry-point guides.

## 2. Scope & Non-Goals

### In Scope
- Add direct HTTPS deep links in `README.md` (under `## Documentation Guides` as a prominent **Featured Guides (`spechatch.dev`)** section) to SpecHatch's strongest entry-point guides:
  - `https://spechatch.dev/guides/spec-driven-development-tools-compared/`
  - `https://spechatch.dev/guides/sync-cursor-claude-copilot-rules/`
  - `https://spechatch.dev/guides/prevent-ai-coding-agent-drift/`
  - `https://spechatch.dev/guides/retrospectives-and-planning-poker/`
  - `https://spechatch.dev/guides/bundled-skills-and-rules/`
- Update `[project.urls]` in `pyproject.toml` so PyPI displays direct sidebar links to `Documentation` (`https://spechatch.dev/guides/getting-started/`), the four core entry-point guides, `Changelog`, `Repository`, and `Issues` alongside `Homepage`.
- Add deterministic offline tests (`tests/test_readme_and_pypi_links.py`) verifying `pyproject.toml` `[project.urls]` and `README.md` deep links without making network calls.

### Out of Scope
- Modifying `spechatch-site` content, routes, or Cloudflare deployment.
- Replacing or removing existing GitHub `docs/*.md` links in `README.md`.
- Changing CLI behavior, MCP tools, or `SpechatchSettings`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `README.md` at the repository root, **WHEN** inspected for `spechatch.dev` guide deep links, **THEN** it contains descriptive Markdown links to all four core entry-point guides (`https://spechatch.dev/guides/spec-driven-development-tools-compared/`, `https://spechatch.dev/guides/sync-cursor-claude-copilot-rules/`, `https://spechatch.dev/guides/prevent-ai-coding-agent-drift/`, and `https://spechatch.dev/guides/retrospectives-and-planning-poker/`) while preserving all existing GitHub `docs/*.md` links and the version badge.
- [x] **AC-2:** **GIVEN** `pyproject.toml` parsed with `tomllib`, **WHEN** inspecting `[project.urls]`, **THEN** `Homepage` points to `https://spechatch.dev`, `Documentation` points to `https://spechatch.dev/guides/getting-started/`, all four core entry-point guide URLs are present as valid HTTPS project URLs, and `Repository` and `Issues` remain intact.
- [x] **AC-3:** **GIVEN** `tests/test_readme_and_pypi_links.py`, **WHEN** executed offline via `make test` / `spechatch test run`, **THEN** all assertions validating `README.md` deep links, `pyproject.toml` `[project.urls]` schema/HTTPS hygiene, and `uv build` wheel metadata compatibility pass with zero network calls.

## 4. Edge Cases, Empty States & Error Handling

- **Trailing slashes & canonical URLs:** All `spechatch.dev/guides/<slug>/` links MUST use canonical HTTPS URLs with trailing slashes so neither GitHub nor PyPI triggers unnecessary redirects.
- **Version bumper compatibility:** `README.md` edits MUST NOT alter the `![Version](https://img.shields.io/badge/version-...-6366f1)` badge or `pyproject.toml`'s `[project].version` field so `spechatch version bump` continues working cleanly.
- **PyPI label length & validity:** Every `[project.urls]` label in `pyproject.toml` MUST be concise (`<= 32` characters) and map to a well-formed `https://` URL (no spaces, no fragments on canonical guide URLs).

## 5. Clarifications / Open Questions

- None.
