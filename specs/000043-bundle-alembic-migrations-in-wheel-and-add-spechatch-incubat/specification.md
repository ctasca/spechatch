---
id: '000043'
kind: spec
title: Bundle Alembic Migrations in Wheel and Add spechatch incubator init
status: done
version: 0.42.0
authors:
- ctasca
created: '2026-12-02 10:11'
updated: '2026-12-02 10:40'
files:
  - alembic.ini
  - Dockerfile
  - src/spechatch/incubator/database.py
  - src/spechatch/incubator/migrations/env.py
  - src/spechatch/incubator_init.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - README.md
tests:
  required: true
  files:
    - tests/test_incubator_init.py
    - tests/test_incubator_migrations.py
    - tests/test_ci_and_packaging.py
---

# 000043 — Bundle Alembic Migrations in Wheel and Add `spechatch incubator init`

## 1. Intent & Problem

When users install `spechatch[incubator]` from PyPI (rather than cloning the `spechatch` repository), two gaps prevent self-hosting the Incubator server:
1. **Alembic migrations are outside the Python package**: `migrations/` currently lives at the repository root and `get_alembic_config()` resolves `Path(__file__).resolve().parents[3] / "migrations"`, which does not exist in an installed wheel. Moving `migrations/` into `src/spechatch/incubator/migrations/` guarantees migrations are packaged inside every `.whl` and `.tar.gz`.
2. **No PyPI-based Docker scaffold for end users**: The repository's `Dockerfile` builds from local `src/`. PyPI users need a one-command generator (`spechatch incubator init`) that creates a self-contained, PyPI-installed `Dockerfile` (plus `.dockerignore`) in their chosen directory without colliding with an existing project `Dockerfile`.

## 2. Scope & Non-Goals

### In Scope
- Move `migrations/` into `src/spechatch/incubator/migrations/` (preserving all 7 Alembic revisions `0001`–`0007`).
- Update `src/spechatch/incubator/database.py` (`get_alembic_config()`) to resolve `Path(__file__).resolve().parent / "migrations"`, update `alembic.ini` (`script_location = src/spechatch/incubator/migrations`), and remove the redundant `COPY migrations ./migrations` line from the repo `Dockerfile`.
- Add `src/spechatch/incubator_init.py` and CLI subcommand `spechatch incubator init`:
  - `--path DIR` (default `.`): target directory (created if it does not exist).
  - `--filename NAME` (default `Dockerfile`): Dockerfile name (must be a plain filename without path separators).
  - `--version VER` (default: installed `spechatch` version; supports `latest` for unpinned `spechatch[incubator,mysql]`).
  - `--force`: overwrite existing target Dockerfile (and `.dockerignore`).
  - **Collision guard**: if `<path>/<filename>` already exists and `--force` is not set, exit `1` with a detailed error suggesting `--filename Dockerfile.spechatch`, `--path <dir>`, or `--force`.
  - **`.dockerignore` handling**: creates a minimal `.dockerignore` (excluding `.git`, `.env`, `.env.*`, `.spechatch`, `.venv`, caches) when absent; preserves an existing `.dockerignore` untouched unless `--force` is passed.
  - Prints copy-paste `docker build` (using `-f <filename>` when non-default) and `docker run -p 8787:8787 -e SPECHATCH_DATABASE_URL=...` next steps.
- Register `incubator` in `INCUBATOR_COMMANDS` (`cli.py`), `COMMAND_DOCS` (`manpage.py`), and `README.md`.
- Add comprehensive unit tests in `tests/test_incubator_init.py` and verify wheel migration packaging in `tests/test_incubator_migrations.py` & `tests/test_ci_and_packaging.py`.

### Out of Scope
- Generating `docker-compose.yml` or Kubernetes manifests.
- Publishing prebuilt Docker images to GHCR.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the `spechatch` package source tree, **WHEN** inspecting `src/spechatch/incubator/migrations/`, **THEN** `env.py`, `script.py.mako`, and all revisions `0001`–`0007` reside inside the package and `get_alembic_config()` points `script_location` to `Path(__file__).resolve().parent / "migrations"` (with `alembic.ini` updated to match).
- [x] **AC-2:** **GIVEN** an empty target directory, **WHEN** `spechatch incubator init [--path DIR]` runs, **THEN** it creates `Dockerfile` (installing `spechatch[incubator,mysql]==<version>`, non-root `USER spechatch`, `HEALTHCHECK` on `/health`, `CMD ["spechatch", "serve", ...]`) and `.dockerignore` with LF line endings and exits `0`.
- [x] **AC-3:** **GIVEN** a directory that already contains `Dockerfile`, **WHEN** `spechatch incubator init` runs without `--filename` and without `--force`, **THEN** it exits `1` without modifying `Dockerfile` and prints a detailed error recommending `--filename`, `--path`, or `--force`.
- [x] **AC-4:** **GIVEN** a directory that already contains `Dockerfile` and `.dockerignore`, **WHEN** `spechatch incubator init --filename Dockerfile.spechatch` runs, **THEN** it creates `Dockerfile.spechatch`, preserves the existing `.dockerignore` untouched, prints `docker build -f Dockerfile.spechatch ...` next steps, and exits `0`.
- [x] **AC-5:** **GIVEN** `--version latest` or `--version 0.42.0` and `--force`, **WHEN** `spechatch incubator init` runs, **THEN** the generated Dockerfile installs `"spechatch[incubator,mysql]"` (for `latest`) or `"spechatch[incubator,mysql]==0.42.0"`, and `--force` overwrites existing files cleanly.
- [x] **AC-6:** **GIVEN** the full test suite and verification checks, **WHEN** `make check` and `spechatch verify` run, **THEN** all lint, typecheck, test, and verification checks pass with 0 issues.
