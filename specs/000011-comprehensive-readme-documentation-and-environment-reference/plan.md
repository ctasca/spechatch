# 000011 — Technical Plan

## 1. Architecture & Modules

- **`README.md`**: Complete user and operator guide organized into Overview & Badges, Installation, Quickstart (Local & Neon PostgreSQL), Full CLI Reference (all 20 subcommands + options), Configuration (`spechatch.project.yml`), Secrets & Environment Variables (`SPECHATCH_*`), Incubator HTTP & SSE API Reference (Auth/RBAC, Ledger, Coordination, JUnit Ingest, Webhooks), Docker Deployment, and Development (`Makefile`) & Roadmap.
- **`.env.example`**: Commented reference file listing all `SPECHATCH_*` variables from `SpechatchSettings` with safe placeholder values.
- **`tests/test_readme_docs.py`**: Automated test asserting:
  1. Every top-level CLI subcommand from `build_parser()` appears in `README.md`.
  2. Every `SPECHATCH_<FIELD>` env var from `SpechatchSettings` appears in both `README.md` and `.env.example`.
  3. The `shields.io` version badge in `README.md` matches `pyproject.toml`.

## 2. Data Contracts & Dependencies

- Zero code changes to runtime CLI/API; zero new dependencies.

## 3. Test Strategy

- `tests/test_readme_docs.py` verified via `make test`, `make lint`, `make typecheck`, and `spechatch verify`.
