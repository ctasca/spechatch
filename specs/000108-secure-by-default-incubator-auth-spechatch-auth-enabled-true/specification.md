---
id: '000108'
kind: spec
title: Secure-by-Default Incubator Auth (SPECHATCH_AUTH_ENABLED=true and spechatch serve)
status: done
version: 0.98.0
created: 2026-12-19 10:17
updated: '2026-12-19 10:23'
tests:
  required: true
  paths:
    - tests/test_settings.py
    - tests/test_incubator_security_and_settings.py
---

# 000108 — Secure-by-Default Incubator Auth (SPECHATCH_AUTH_ENABLED=true and spechatch serve)

## 1. Intent & Problem

Today `SpechatchSettings.auth_enabled` defaults to `False`, so running `spechatch serve` without flags or environment variables starts the Incubator server in **unauthenticated superuser open mode** on `127.0.0.1` — granting any local process or untrusted AI agent on localhost full superuser privileges (API key creation/revocation, human-only approvals, webhook management). In addition, the official `Dockerfile` (`CMD ["spechatch", "serve", "--host", "0.0.0.0", "--port", "8787"]`) fails at startup unless the operator explicitly remembers to pass `SPECHATCH_AUTH_ENABLED=true`.

`spechatch serve` already provides an explicit opt-out flag (`--allow-insecure-open-mode`). Flipping the default so authentication is **enabled by default** (`SPECHATCH_AUTH_ENABLED=true`) makes both local `spechatch serve` and Docker/Cloud Run deployments secure out of the box ahead of `v1.0.0`, while keeping explicit opt-out paths (`--allow-insecure-open-mode` or `SPECHATCH_AUTH_ENABLED=false` on loopback) clear and auditable.

## 2. Scope & Non-Goals

### In Scope
- Change `SpechatchSettings.auth_enabled` default from `False` to `True` in `src/spechatch/settings.py`.
- Update `spechatch serve` (`_cmd_serve` and parser help text in `src/spechatch/cli.py`):
  - Default behavior: starts with `auth_enabled=True` on both loopback (`127.0.0.1`) and non-loopback (`0.0.0.0`) binds.
  - `--auth`: preserved as a backward-compatible explicit flag that forces `SPECHATCH_AUTH_ENABLED=true` (even if `SPECHATCH_AUTH_ENABLED=false` is set in the environment).
  - `--allow-insecure-open-mode`: explicitly enables unauthenticated superuser open mode (`SPECHATCH_AUTH_ENABLED=false`, clearing settings cache) and prints a clear warning to `stderr`; remains mutually exclusive with `--auth`.
  - Non-loopback safety guard preserved: if `SPECHATCH_AUTH_ENABLED=false` is set in the environment and the host is non-loopback (`0.0.0.0`, etc.) without `--allow-insecure-open-mode`, `spechatch serve` continues to refuse to bind with exit code `1`.
  - Loopback env opt-out preserved: if `SPECHATCH_AUTH_ENABLED=false` is explicitly set in the environment on loopback (`127.0.0.1`/`localhost`/`::1`), open mode still works (printing a warning to `stderr`).
- Update CLI docs, man page, and project references to reflect secure-by-default auth:
  - `.env.example`, `README.md`, `SECURITY.md`, `docs/incubator-setup.md`, `src/spechatch/manpage.py`, `docs/cli-reference.md`.
- Update and expand automated tests in `tests/test_settings.py` and `tests/test_incubator_security_and_settings.py`.

### Out of Scope
- Removing `--auth` (kept for backward compatibility with existing scripts, CI, and `make sh-serve AUTH=1`).
- Changing the Incubator RBAC model, API key format, or `/auth/*` endpoints.
- Auto-creating a default superuser password (operators continue to use `spechatch incubator init` / `spechatch admin`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a clean environment with `SPECHATCH_AUTH_ENABLED` unset, **WHEN** `load_settings()` or `get_settings()` is called, **THEN** `settings.auth_enabled` is `True`.
- [x] **AC-2:** **GIVEN** `SPECHATCH_AUTH_ENABLED` unset, **WHEN** `spechatch serve` runs on loopback (`127.0.0.1`) or non-loopback (`--host 0.0.0.0`), **THEN** `uvicorn.run` starts with `get_settings().auth_enabled is True` without requiring `--auth`.
- [x] **AC-3:** **GIVEN** `spechatch serve --allow-insecure-open-mode` invoked (on loopback or non-loopback) with `SPECHATCH_AUTH_ENABLED` unset or `true`, **WHEN** `_cmd_serve` runs, **THEN** it sets `SPECHATCH_AUTH_ENABLED=false`, prints a clear open-mode warning to `stderr`, and starts `uvicorn.run` with `get_settings().auth_enabled is False`.
- [x] **AC-4:** **GIVEN** `SPECHATCH_AUTH_ENABLED=false` in the environment, **WHEN** `spechatch serve --host 0.0.0.0` runs without `--allow-insecure-open-mode`, **THEN** it refuses to bind and exits with code `1`; **AND** when `spechatch serve --auth` runs, **THEN** `--auth` overrides the env var and starts with `auth_enabled is True`; **AND** when `spechatch serve --auth --allow-insecure-open-mode` runs, **THEN** it exits with code `1` rejecting the conflicting flags.
- [x] **AC-5:** **GIVEN** `.env.example`, `README.md`, `SECURITY.md`, `docs/incubator-setup.md`, `src/spechatch/manpage.py`, and `docs/cli-reference.md`, **WHEN** checked by the test suite (`make check`), **THEN** all documentation reflects `SPECHATCH_AUTH_ENABLED=true` as the default and all tests pass with zero issues.

## 4. Edge Cases, Empty States & Error Handling

- **Conflicting flags (`--auth` + `--allow-insecure-open-mode`):** Rejected immediately with exit code `1` and an explicit error on `stderr` before touching `os.environ` or starting `uvicorn`.
- **Prefixed project env isolation (`<PREFIX>_AUTH_ENABLED`):** Existing security invariant remains intact — project-prefixed `*_AUTH_ENABLED` variables still cannot override or disable server-level `SPECHATCH_AUTH_ENABLED`.
- **Explicit loopback open mode via env (`SPECHATCH_AUTH_ENABLED=false spechatch serve`):** Continues to work on loopback (`127.0.0.1`, `localhost`, `::1`) while emitting an open-mode warning to `stderr` so operators never miss that auth is disabled.
- **Docker default command (`CMD ["spechatch", "serve", "--host", "0.0.0.0", "--port", "8787"]`):** Now starts cleanly with auth enabled by default without requiring extra env vars.

## 5. Clarifications / Open Questions

- None. Flag precedence (`--auth` vs. `--allow-insecure-open-mode` vs. `SPECHATCH_AUTH_ENABLED`), non-loopback refusal guard, and backward compatibility are fully defined.
