# 000021 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/settings.py`**:
  - Add `incubator_auto_sync: bool = False` to `SpechatchSettings` and `incubator_auto_sync: bool | None = None` to `_OptionalSettingsFields`.
- **`src/spechatch/mcp_server.py`**:
  - Add helper `_resolve_remote(remote: bool | None) -> tuple[bool, bool]` returning `(use_remote, is_implicit_auto)`:
    - If `remote is not None`: returns `(remote, False)`.
    - Otherwise reads `load_settings(cwd=self.cwd, global_env=self.global_env).incubator_auto_sync`: returns `(auto, auto)`.
  - Update `context`, `new_spec`, `step`, `roadmap_sync` (and their `@mcp.tool()` wrappers) to accept `remote: bool | None = None`:
    - When `use_remote` is `True` and `is_implicit_auto` is `True`, catch `IncubatorClientError`, continue locally, and attach `"warning": f"Auto-sync skipped: {exc}"` (and `"synced_remote": False` / `"auto_synced": False`).
    - When `use_remote` is `True` and `is_implicit_auto` is `False` (explicit `remote=True`), preserve strict `{"error": str(exc)}` behavior.
- **`src/spechatch/manpage.py`**:
  - Add `"incubator_auto_sync"` description to `_ENV_DESCRIPTIONS`.
- **`.env.example` & `README.md`**:
  - Document `SPECHATCH_INCUBATOR_AUTO_SYNC` under Client / Developer Machine Settings in `.env.example` and in the `SPECHATCH_*` table + `spechatch mcp` section of `README.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies.
- Environment variable: `SPECHATCH_INCUBATOR_AUTO_SYNC` (default `false`).

## 3. Test Strategy

- `tests/test_mcp_auto_sync.py`:
  - `load_settings()` defaults `incubator_auto_sync` to `False` and respects `SPECHATCH_INCUBATOR_AUTO_SYNC=true` and `SPECHATCH_<PREFIX>_INCUBATOR_AUTO_SYNC`.
  - With `SPECHATCH_INCUBATOR_AUTO_SYNC=true` and a live TestClient Incubator: `new_spec`, `roadmap_sync`, `step`, and `context` automatically sync without passing `remote=True`.
  - Explicit `remote=False` (and `offline=True`) bypasses the Incubator even when `SPECHATCH_INCUBATOR_AUTO_SYNC=true`.
  - When Incubator is unreachable: implicit auto-sync succeeds locally with `"warning"`, while explicit `remote=True` returns `"error"`.
- `tests/test_readme_docs.py`:
  - Verifies `SPECHATCH_INCUBATOR_AUTO_SYNC` is documented in `.env.example` and `README.md`.
