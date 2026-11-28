# 000012 — Technical Plan

## 1. Architecture & Modules

- **`migrations/versions/0005_project_settings.py`** *(new)*:
  - Creates `<prefix>project_settings` table keyed by `project_id` with reversible `downgrade()`.
- **`src/spechatch/incubator/models.py`**:
  - Adds `ProjectSettings` SQLModel table (registered in `_PREFIXED_MODELS`).
  - Adds `ProjectSettingsView` and `ProjectSettingsUpdateRequest` Pydantic schemas.
- **`src/spechatch/settings.py`**:
  - Removes `auth_enabled` from prefixed override loading so `SPECHATCH_<PREFIX>_AUTH_ENABLED` can never override server-level `SPECHATCH_AUTH_ENABLED`.
- **`src/spechatch/incubator/routes_auth.py` & `routes_coordination.py`**:
  - Seeds `ProjectSettings` on `POST /projects`.
  - Adds `GET /projects/{slug}/settings` (`viewer+`) and `PATCH /projects/{slug}/settings` (`owner` / `superuser` only).
  - Enforces `max_lease_ttl_seconds` in `claim_spec` and surfaces `active_constitution_hash` in `get_project_context`.
- **`src/spechatch/cli.py` & `src/spechatch/client.py`**:
  - Adds `--allow-insecure-open-mode` guard to `spechatch serve` for non-loopback binds when `auth_enabled=False`.
  - Adds `spechatch admin init [--username] [--full-name] [--key-name]` subcommand.
  - Adds `get_project_settings()` & `update_project_settings()` to `IncubatorClient`.
- **`README.md`**:
  - Documents `spechatch admin init`, `--allow-insecure-open-mode`, and `GET/PATCH /projects/{slug}/settings`.

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies.

## 3. Test Strategy

- `tests/test_incubator_migrations.py`: Verify `0005_project_settings` upgrade & downgrade to `0004_health_and_webhooks`.
- `tests/test_incubator_security_and_settings.py`:
  - Auto-creation of `project_settings` on `POST /projects`, `GET /settings`, `PATCH /settings` (`owner` allowed, `maintainer`/`developer` `403`), `max_lease_ttl_seconds` enforcement on `claim` (`400`).
  - `SPECHATCH_<PREFIX>_AUTH_ENABLED=false` cannot override `SPECHATCH_AUTH_ENABLED=true`.
  - `spechatch serve --host 0.0.0.0` exits `1` when `auth_enabled=False` without `--allow-insecure-open-mode`.
  - `spechatch admin init` creates superuser + working `shk_*` API key directly in DB.
- `tests/test_readme_docs.py`: Confirms `admin` command and all `SPECHATCH_*` vars stay documented.
