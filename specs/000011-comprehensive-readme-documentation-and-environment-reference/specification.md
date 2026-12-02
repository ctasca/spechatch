---
id: '000011'
kind: spec
title: Comprehensive README Documentation and Environment Reference
status: done
version: 0.11.1
authors:
- carlo.tasca
created: 2026-11-28 10:59
updated: 2026-11-28 11:02
tests:
  required: true
  pytest:
  - tests/test_readme_docs.py
---

# 000011 — Comprehensive README Documentation and Environment Reference

## 1. Intent & Problem

Through Phases 1–3 (`v0.11.0`), `spechatch` has grown into a full Spec-Driven Development CLI and multi-project FastAPI/SQLModel/Neon PostgreSQL incubator server with 18+ CLI subcommands, project-scoped secret management, multi-project RBAC, atomic IDs, human checkpoints, living revisions, soft leases, Epics DAG, SSE/webhooks, staged drift verification, and JUnit CI regression attribution. However, `README.md` currently contains only a single heading (`# spechatch`) and `.env.example` does not yet exist. Before starting Phase 4, the repository needs complete, accurate, user-ready documentation backed by an automated documentation-drift test.

## 2. Scope & Non-Goals

### In Scope
- **Comprehensive `README.md`:**
  - Project overview, version badge (`![Version](https://img.shields.io/badge/version-<ver>-6366f1)` synced by `make bump-version`), and core SDD principles.
  - Installation (`uv`, core CLI vs `[incubator]` extra) and Quickstart (both standalone local mode and live Neon PostgreSQL incubator mode).
  - Complete **CLI Reference** documenting every subcommand and its options/flags (`init`, `constitute`, `skills`, `rules`, `agents`, `new`, `step`, `install-hooks`, `verify`, `test` & `test ingest`, `roadmap`, `secret`, `serve`, `bootstrap`, `approve`, `revise`, `claim`, `epic`, `context`, `sync`).
  - **Configuration Reference (`spechatch.project.yml`):** `project`, `secret_prefix`, `mode: advisory | strict`, `paths`, `artifacts`, `counters`, `tests`, `statuses`, `hooks` (with optional `kinds:` filter), `agents`, and `commands`.
  - **Secrets & Environment Variables Reference (`SPECHATCH_*`):** all `SpechatchSettings` fields, precedence (`env > .spechatch/.env > .env > ~/.config/spechatch/.env`), project-prefixed global keys (`SPECHATCH_<PREFIX>_<KEY>`), and Neon PostgreSQL setup.
  - **Incubator REST & SSE API Reference:** Auth/RBAC (`owner | maintainer | developer | viewer`, `actor_type: human | agent | ci`, `SPECHATCH_AUTH_ENABLED=false` open mode), Ledger, Coordination, Epics DAG, JUnit Ingest, Webhooks (HMAC-SHA256), and Docker deployment (`Dockerfile`).
  - **Development & Quality Gates (`Makefile`):** `make lint`, `make format`, `make typecheck`, `make test`, `make check`, `make bump-version`, `make build-wheel`, and Roadmap summary (Phases 1–3 shipped, Phase 4 planned).
- **`.env.example`:** Complete, commented template of all `SPECHATCH_*` environment variables matching `SpechatchSettings`.
- **Automated Doc-Drift Test (`tests/test_readme_docs.py`):** Verifies that every CLI subcommand registered in `build_parser()`, every `SPECHATCH_*` field in `SpechatchSettings`, and the current version badge appear accurately in `README.md` and `.env.example`.

### Out of Scope
- Phase 4 features (MCP server, Claude/Codex agent sync targets, React Web Board) — listed only briefly under "Planned (Phase 4)".
- Changing any CLI behavior or API contracts.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `tests/test_readme_docs.py` introspects `build_parser()` in `src/spechatch/cli.py`, THE SYSTEM SHALL verify that every registered top-level CLI command is documented in `README.md`.
- [x] **AC-2:** WHEN `tests/test_readme_docs.py` introspects `SpechatchSettings.model_fields` in `src/spechatch/settings.py`, THE SYSTEM SHALL verify that every `SPECHATCH_*` environment variable is documented in both `README.md` and `.env.example`.
- [x] **AC-3:** WHEN `README.md` is inspected, THE SYSTEM SHALL contain the `shields.io` version badge compatible with `scripts/bump_version.py`, quickstart flows (local + Neon PostgreSQL), complete CLI options, `spechatch.project.yml` reference, REST/SSE API table, Docker usage, and Makefile workflow.

## 4. Edge Cases, Empty States & Error Handling

- **Version bump compatibility:** Ensure the version badge in `README.md` uses the exact format `![Version](https://img.shields.io/badge/version-<version>-6366f1)` expected by `scripts/bump_version.py`.
- **No secrets in `.env.example`:** Use placeholder example values only (never real Neon credentials or API keys).

## 5. Clarifications / Open Questions

- None. All documented commands, options, endpoints, and settings reflect the live `v0.11.0` codebase.
