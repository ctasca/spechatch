---
id: HF-0008
kind: hotfix
title: Add --auth flag to spechatch serve
status: done
version: 0.61.3
authors:
- ctasca
created: '2026-12-07 10:54'
updated: '2026-12-07 11:11'
files:
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_incubator_security_and_settings.py
---

# HF-0008 — Add `--auth` Flag to `spechatch serve`

## 1. Incident Summary & Impact

Starting the Incubator server with authentication enabled currently requires prefixing the command with an environment variable:

```bash
SPECHATCH_AUTH_ENABLED=true spechatch serve
```

While `spechatch serve` exposes `--allow-insecure-open-mode` (a safety opt-in that only bypasses the non-loopback refusal when binding e.g. `--host 0.0.0.0` with `SPECHATCH_AUTH_ENABLED=false`), there is no dedicated CLI flag to enable authentication directly. Operators frequently forget the `SPECHATCH_AUTH_ENABLED=true` prefix and accidentally start the local server in unauthenticated open mode.

## 2. Root Cause & Immediate Fix

- Add `--auth` (`action="store_true"`) to `spechatch serve` in `src/spechatch/cli.py`:
  - Help text: `"Enable Bearer API-key authentication and RBAC (sets SPECHATCH_AUTH_ENABLED=true)."`
- In `_cmd_serve(args)`:
  1. Reject conflicting flags (`--auth` and `--allow-insecure-open-mode` together) with exit code `1` and a clear error on `stderr`.
  2. When `args.auth` is `True`, set `os.environ["SPECHATCH_AUTH_ENABLED"] = "true"` and call `get_settings.cache_clear()` before loading `get_settings()` and invoking `uvicorn.run(...)`. Setting the env var ensures both in-process `create_app()` and `--reload` child subprocesses inherit `auth_enabled=True` through `pydantic-settings` (`get_settings()`).
  3. Update the non-loopback refusal error message to mention `--auth` alongside `SPECHATCH_AUTH_ENABLED=true`.
- Update `src/spechatch/manpage.py` (`serve` examples & description) and regenerate `docs/cli-reference.md` via `spechatch man --markdown`.
- Add unit tests in `tests/test_incubator_security_and_settings.py` covering `--auth` on loopback, `--auth --host 0.0.0.0`, and the `--auth` + `--allow-insecure-open-mode` conflict.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `SPECHATCH_AUTH_ENABLED` is unset or `false`, **WHEN** the user runs `spechatch serve --auth`, **THEN** `get_settings().auth_enabled` resolves to `True` (and `SPECHATCH_AUTH_ENABLED=true` is exported for `--reload` workers) and `uvicorn.run` is invoked.
- [x] **AC-2:** **GIVEN** `SPECHATCH_AUTH_ENABLED` is unset or `false` and `--host 0.0.0.0` is passed, **WHEN** the user runs `spechatch serve --auth --host 0.0.0.0`, **THEN** the non-loopback open-mode guard allows startup without requiring `--allow-insecure-open-mode`.
- [x] **AC-3:** **GIVEN** both `--auth` and `--allow-insecure-open-mode` are passed to `spechatch serve`, **WHEN** the command executes, **THEN** it exits with code `1`, prints a clear conflict error to `stderr`, and does not start `uvicorn`.
- [x] **AC-4:** **GIVEN** `spechatch serve --help`, `spechatch man serve`, and `docs/cli-reference.md`, **WHEN** `make check` and `spechatch verify` run, **THEN** `--auth` is documented consistently and all checks pass with 0 issues.
