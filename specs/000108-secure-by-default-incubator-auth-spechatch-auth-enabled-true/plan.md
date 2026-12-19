# 000108 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/settings.py`:**
  - Change `SpechatchSettings.auth_enabled: bool = True` (was `False`).
- **`src/spechatch/cli.py`:**
  - In `_cmd_serve`:
    - Keep mutual-exclusion check for `--auth` and `--allow-insecure-open-mode`.
    - If `auth_flag`: set `os.environ["SPECHATCH_AUTH_ENABLED"] = "true"` and `get_settings.cache_clear()`.
    - Else if `allow_insecure`: set `os.environ["SPECHATCH_AUTH_ENABLED"] = "false"` and `get_settings.cache_clear()`.
    - Preserve non-loopback refusal guard when `not settings.auth_enabled and args.host not in _LOOPBACK_HOSTS and not allow_insecure`.
    - When starting with `not settings.auth_enabled`, emit a clear `Warning: Incubator running in unauthenticated open mode...` notice to `stderr`.
  - Update `serve` parser help strings for `--auth` and `--allow-insecure-open-mode` to reflect that authentication is enabled by default.
- **Docs & Reference Sync:**
  - `.env.example`: set `SPECHATCH_AUTH_ENABLED=true` and update comment.
  - `src/spechatch/manpage.py`: update `serve` description/examples and `auth_enabled` env description; regenerate `docs/cli-reference.md` via `uv run spechatch man --markdown -o docs/cli-reference.md`.
  - `README.md`, `SECURITY.md`, `docs/incubator-setup.md`: reflect that auth is enabled by default and `--allow-insecure-open-mode` opts into local open mode.

## 2. Data Contracts & Dependencies

- **Breaking default change (pre-1.0 minor bump `0.98.0`):** `SpechatchSettings.auth_enabled` default flips from `False` to `True`.
- No new dependencies, no DB migrations, no MCP schema changes.

## 3. Test Strategy

- **`tests/test_settings.py`:** Update default assertion to `assert settings.auth_enabled is True`, and test explicit `SPECHATCH_AUTH_ENABLED=false` override.
- **`tests/test_incubator_security_and_settings.py`:**
  - Verify `spechatch serve` (loopback and `0.0.0.0`) defaults to `auth_enabled=True` without `--auth` (AC-2).
  - Verify `spechatch serve --allow-insecure-open-mode` enables open mode (`auth_enabled=False`) and logs a warning to `stderr` (AC-3).
  - Verify `SPECHATCH_AUTH_ENABLED=false` still refuses non-loopback without `--allow-insecure-open-mode`, `--auth` overrides `SPECHATCH_AUTH_ENABLED=false`, and `--auth --allow-insecure-open-mode` exits `1` (AC-4).
- **`tests/test_readme_docs.py` & full suite:** Verify CLI reference and docs integrity (AC-5).
