---
id: '000112'
kind: spec
title: Simplify README.md, Consolidate Deep References into docs/, and Improve PyPI SEO Keywords
status: done
version: 0.101.1
created: 2026-12-19 12:47
updated: '2026-12-20 11:28'
tests:
  required: true
  paths:
    - tests/test_readme_docs.py
---

# 000112 — Simplify `README.md`, Consolidate Deep References into `docs/`, and Improve PyPI SEO Keywords

## 1. Intent & Problem

`README.md` has grown to ~1,150 lines — over 600 lines of which duplicate the full CLI Reference already maintained in `docs/cli-reference.md` and `https://spechatch.dev/guides/cli-reference/`, alongside exhaustive `SPECHATCH_*` environment variable tables, Incubator HTTP/SSE API endpoints, and full YAML configuration dumps. This wall of reference text overwhelms first-time visitors on GitHub and PyPI, competes with `spechatch.dev/guides/` via duplicate content, and keeps deep reference details (such as all `SPECHATCH_*` variables and HTTP/SSE endpoints) outside `docs/` where `spechatch.dev/guides/index.json` and `/spechatch-ask` can index them.

Streamlining `README.md` into a welcoming, scannable ~200–250 line landing page while consolidating all exhaustive reference tables into `docs/` — and expanding `pyproject.toml` PyPI `keywords` — improves developer onboarding, concentrates SEO authority on `spechatch.dev/guides/`, and makes `/spechatch-ask` more comprehensive.

## 2. Scope & Non-Goals

### In Scope
- **Consolidate deep references into `docs/` (single source of truth for `spechatch.dev/guides/` and `/spechatch-ask`):**
  - Add a complete **Environment Variables (`SPECHATCH_*`) Reference** section to `docs/project-config-reference.md` covering every field in `SpechatchSettings` (`SPECHATCH_*`), matching `.env.example`.
  - Ensure `docs/incubator-setup.md` includes the concise **Incubator HTTP & SSE API** endpoint table and Auth/RBAC summary previously only in `README.md`.
- **Streamline `README.md` (~200–260 lines):**
  - Hero header, badges (preserving exact `![Version](https://img.shields.io/badge/version-<ver>-6366f1)` badge for `spechatch version bump`), crisp value proposition, and demo/visual showcase.
  - **Why SpecHatch / Core Pillars:** Scannable, keyword-rich bullets covering SDD (`strict` mode, BDD `GIVEN / WHEN / THEN`), Native MCP Server (11/5 tools), Universal Agent Rules & Skills Compiler (Antigravity, Cursor, Claude Code, Codex, Copilot, Windsurf, Cline, Roo, Continue), Architectural Decisions (`DEC-*`), IDE Sandbox Policy Compiler, Security Audit & Scan, Brownfield Hatch, Local Search, and optional Incubator Server.
  - **Quickstart (30 seconds):** Install (`uv tool install` / `pip install`) → `spechatch setup` → `spechatch new` → `spechatch verify`.
  - **Everyday Commands (10–12 core commands)** with a direct link to full CLI reference (`docs/cli-reference.md` and `https://spechatch.dev/guides/cli-reference/`).
  - **Documentation Guides Hub:** Links to all 8 guides under `https://github.com/ctasca/spechatch/blob/main/docs/...` (PyPI-safe) and `https://spechatch.dev/guides/`.
  - **Optional Team Incubator & Docker** brief overview linking to `docs/incubator-setup.md`.
  - **Contributing & License** footer.
- **Improve PyPI SEO metadata in `pyproject.toml`:**
  - Expand `project.keywords` with high-intent search terms (`cursor`, `claude-code`, `codex`, `windsurf`, `adr`, `architectural-decisions`, `sandbox`, `bdd`, `specifications`, `developer-tools`) while keeping existing keywords intact.
- **Update automated doc-guard tests in `tests/test_readme_docs.py`:**
  - Keep CLI command coverage enforced against `docs/cli-reference.md` (single source of truth).
  - Enforce `SPECHATCH_*` env var coverage against `docs/project-config-reference.md` AND `.env.example` (single source of truth).
  - Keep `README.md` version badge sync, PyPI-safe GitHub guide links (`docs/*.md`), and guide/image integrity checks intact.
  - Add a length/conciseness sanity guard (e.g. `README.md` stays `<= 320` lines) so `README.md` does not silently bloat back to 1,100+ lines.
- Update `.agents/rules/always-use-pydantic-settings.md` (and `.cursor/rules/` mirror) to reference `docs/project-config-reference.md` alongside `.env.example` when adding new `SPECHATCH_*` env vars.

### Out of Scope
- Changing any CLI command behavior, flags, or MCP tools.
- Editing external `spechatch-site` repository files (guides synced from `docs/` separately).
- Removing any of the 8 existing guides under `docs/`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the updated `README.md`, **WHEN** inspected, **THEN** it is concise (`<= 320` lines), preserves the exact `![Version](https://img.shields.io/badge/version-<ver>-6366f1)` badge, includes Quickstart, keyword-rich Core Pillars, a compact everyday commands table, and PyPI-safe GitHub links (`https://github.com/ctasca/spechatch/blob/main/docs/...`) to all 8 guides plus `https://spechatch.dev/guides/`.
- [x] **AC-2:** **GIVEN** `docs/project-config-reference.md` and `.env.example`, **WHEN** `tests/test_readme_docs.py` runs, **THEN** every `SPECHATCH_*` field in `SpechatchSettings` is documented in both `docs/project-config-reference.md` and `.env.example`, and `docs/incubator-setup.md` contains the Incubator HTTP & SSE API endpoint reference.
- [x] **AC-3:** **GIVEN** `docs/cli-reference.md`, **WHEN** `tests/test_readme_docs.py` runs, **THEN** every top-level CLI subcommand registered in `build_parser()` is documented in `docs/cli-reference.md` (and matches `render_markdown_reference(...)` with zero drift).
- [x] **AC-4:** **GIVEN** `pyproject.toml`, **WHEN** inspected, **THEN** `project.keywords` retains all existing keywords and adds PyPI SEO keywords (`cursor`, `claude-code`, `codex`, `windsurf`, `adr`, `sandbox`, `bdd`, `specifications`).
- [x] **AC-5:** **GIVEN** the full test suite and quality gates, **WHEN** `make check` and `spechatch verify` run, **THEN** all tests (including `tests/test_readme_docs.py` and `spechatch version bump` README badge sync) pass with zero issues.

## 4. Edge Cases, Empty States & Error Handling

- **Version bumper compatibility:** `src/spechatch/versioning.py` updates `![Version](https://img.shields.io/badge/version-<ver>-6366f1)` in `README.md`; preserving this exact badge format guarantees `spechatch version bump` and `spechatch_version` continue syncing `README.md` cleanly.
- **PyPI relative links:** PyPI strips or breaks relative `./docs/...` links; all guide links in `README.md` must continue using absolute `https://github.com/ctasca/spechatch/blob/main/docs/...` or `https://spechatch.dev/guides/...` URLs.
- **No lost documentation:** Every `SPECHATCH_*` env var and Incubator HTTP/SSE endpoint removed from `README.md` must exist in `docs/project-config-reference.md` or `docs/incubator-setup.md` before trimming `README.md`.

## 5. Clarifications / Open Questions

- None. Option B (streamlined README + consolidated `docs/` single source of truth + expanded `pyproject.toml` keywords) is confirmed.
- **v0.101.2 follow-up revision:** Added a **Built with SpecHatch (Live Example)** dogfooding callout under `What Gets Created in Git` pointing directly to this repo's `specs/`, `ROADMAP.md`, `constitution.md`, `DEC-*` decisions, `spechatch.project.yml`, and spec `000112`, linked `CHANGELOG.md` in the footer, and restored the custom SpecHatch Specs badge (`162 verified`).
- **v0.101.3 fix:** Replaced bare `https://spechatch.dev/guides/` link (404 on Starlight) in `README.md` with `https://spechatch.dev`, added a regression guard in `tests/test_readme_docs.py`, removed the looping demo GIF, upgraded `your-repo/` tree visuals with folder/file icons, and promoted **Built with SpecHatch (Live Example)** into a dedicated standout section.
- **v0.101.4 fix:** Fixed GitHub monospace alignment and line-width clipping in the `your-repo/` tree (`<= 79` chars, exact column alignment) and prevented emoji/link and command-flag wrapping in `Built with SpecHatch` and `Everyday Commands` tables using `&nbsp;` and `<br>`.
- **v0.101.5 addition:** Added dedicated `docs/agent-security-and-prompt-injection.md` guide (Project Overview, 4-layer defense-in-depth approach, supporting evidence/test suites, and known limitations) and linked it from `README.md`.
- **v0.101.7 addition:** Added the Skills Directory (`Grade A 100/100`) badge and `specdriven.ai` methodology attribution in `README.md`.
