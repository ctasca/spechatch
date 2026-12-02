---
id: '000042'
kind: spec
title: Modernize Incubator Dockerfile and Add .dockerignore
status: done
version: 0.41.0
authors:
- ctasca
created: '2026-12-01 16:55'
updated: '2026-12-01 16:58'
files:
  - Dockerfile
  - .dockerignore
tests:
  required: true
  files:
    - tests/test_ci_and_packaging.py
---

# 000042 — Modernize Incubator Dockerfile and Add `.dockerignore`

## 1. Intent & Problem

The existing `Dockerfile` predates PEP 639 `license-files = ["LICENSE"]`, MySQL/MariaDB support (`--extra mysql`), and `/health` liveness probing:
1. `COPY` omitted `LICENSE`, breaking `uv_build` during `uv sync`.
2. Only `--extra incubator` was installed, leaving MySQL/MariaDB connections without `pymysql`.
3. No `HEALTHCHECK` was declared for `/health`.
4. No `.dockerignore` existed to keep `.git/`, `.venv/`, local `.env` files, and caches out of the build context.
5. Running `uv run` as PID 1 added startup overhead and indirection for `SIGTERM` shutdown.

## 2. Scope & Non-Goals

### In Scope
- Update `Dockerfile`:
  - Copy `LICENSE` alongside `pyproject.toml`, `uv.lock`, `README.md`, and `alembic.ini`.
  - Use layered `uv sync --frozen --no-install-project --extra incubator --extra mysql` before copying `migrations/` and `src/` for faster rebuild caching.
  - Enable `UV_COMPILE_BYTECODE=1` and prepend `/app/.venv/bin` to `PATH`.
  - Run `spechatch serve --host 0.0.0.0 --port 8787` directly as non-root `USER spechatch`.
  - Add a zero-dependency Python stdlib `HEALTHCHECK` probing `http://127.0.0.1:8787/health`.
- Add `.dockerignore` excluding `.git`, `.venv`, `.env*`, `.spechatch`, `dist`, `specs`, `tests`, and caches.
- Add unit tests in `tests/test_ci_and_packaging.py` verifying `Dockerfile` and `.dockerignore`.

### Out of Scope
- Publishing Docker images to GHCR in CI (can be added in a separate spec if desired).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `Dockerfile`, **WHEN** inspecting build steps, **THEN** `LICENSE` is copied into `/app`, both `--extra incubator` and `--extra mysql` are installed with `--frozen`, and `uv sync --no-install-project` is layered before `COPY src`.
- [x] **AC-2:** **GIVEN** `Dockerfile`, **WHEN** inspecting runtime configuration, **THEN** it runs as non-root `USER spechatch`, invokes `spechatch serve` directly via `/app/.venv/bin` on `PATH`, and defines a `HEALTHCHECK` probing `/health`.
- [x] **AC-3:** **GIVEN** `.dockerignore`, **WHEN** inspected, **THEN** it excludes `.git`, `.venv`, `.env*`, `.spechatch`, `dist`, `tests`, and Python caches.
- [x] **AC-4:** **GIVEN** `tests/test_ci_and_packaging.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks pass with 0 issues.
