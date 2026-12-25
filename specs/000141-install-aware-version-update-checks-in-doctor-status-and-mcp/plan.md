# 000141 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/settings.py`**:
  - Add `no_update_check: bool = False` to `SpechatchSettings` and `no_update_check: bool | None = None` to `_OptionalSettingsFields`.
- **`src/spechatch/version_check.py`** (new stdlib-only module):
  - `InstallInfo`, `VersionCheckResult` Pydantic models.
  - `detect_install_info()`: inspects `importlib.metadata.distribution("spechatch").read_text("direct_url.json")` (PEP 610) for `dir_info.editable`, then falls back to `sys.prefix` heuristics (`uv/tools`, `pipx/venvs`, default `pip`).
  - `check_for_update()`: 24h JSON cache at `~/.cache/spechatch/version-check.json`, `urllib.request` PyPI lookup (`https://pypi.org/pypi/spechatch/json`, strict timeout), stable SemVer comparison, and CLI↔Incubator skew detection.
  - `format_cli_update_nudge()`: returns one-line `stderr` nudge or `None` (always `None` for editable installs).
- **`src/spechatch/doctor.py`**:
  - Extract Incubator `/health` `version` from `_check_incubator()` (helper returning `(DoctorCheck, server_version)`).
  - Add `_check_version(settings, skip_remote=skip_remote, timeout=timeout, incubator_version=incubator_version)` to `run_doctor()`.
- **`src/spechatch/cli.py`**:
  - In `_cmd_status()`: after printing non-JSON output on an interactive TTY (when not `--local`, not `CI`, not `settings.no_update_check`), print `format_cli_update_nudge(check_for_update(..., timeout=1.0))` to `sys.stderr` if non-empty.
- **`src/spechatch/mcp_server.py`**:
  - In `spechatch_context`: call `check_for_update(allow_network=False, no_update_check=settings.no_update_check)` and include `update_available` in the returned dict only when `update_available` is `True`.
- **`.env.example` & `docs/project-config-reference.md`**:
  - Document `SPECHATCH_NO_UPDATE_CHECK=false`.

## 2. Data Contracts & Dependencies

- Zero new external dependencies (uses stdlib `importlib.metadata`, `urllib.request`, `json`, `time`, `sys`, `os`, `pathlib`, plus existing `pydantic`).
- New typed env var: `SPECHATCH_NO_UPDATE_CHECK` (`bool`, default `False`).

## 3. Test Strategy

- **`tests/test_version_check.py`**:
  - Unit tests for `detect_install_info()` across editable (`direct_url.json`), `uv-tool`, `pipx`, and `pip`.
  - Cache hit/miss/TTL/corrupt-cache/unwritable-cache tests, prerelease filtering, offline silent fallback, and `SPECHATCH_NO_UPDATE_CHECK=true`.
  - CLI↔Incubator skew detection for both editable (`Restart 'spechatch serve'`) and non-editable installs.
  - Integration tests for `run_doctor()` (`version` check), `spechatch status` (`stderr` nudge vs. suppression for editable/`--json`/`--local`/`CI=true`), and `spechatch_context` (cache-only `update_available`).
- Run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
