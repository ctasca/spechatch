# 000083 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/self_update.py` (NEW):**
  - `SelfUpdateError(RuntimeError)`
  - `InstallMethod = Literal["uv_tool", "pipx", "pip", "editable"]`
  - `SelfUpdatePlan(BaseModel)`: Structured result for both human text and `--json`.
  - `parse_semver_tuple(raw: str) -> tuple[int, int, int, int, str]` & `is_newer_version(current: str, latest: str) -> bool`.
  - `detect_install_method(executable: Path | None = None, *, direct_url_data: dict[str, Any] | None = None) -> tuple[InstallMethod, list[str] | None]`: Checks PEP 610 `direct_url.json` for editable installs, then checks executable path for `uv/tools` or `pipx/venvs`, falling back to `[str(exe), "-m", "pip", "install", "--upgrade", "spechatch"]`.
  - `fetch_latest_pypi_version(*, timeout: float = 10.0, pypi_url: str = PYPI_JSON_URL, current_version: str = "0.0.0") -> str`: Stdlib `urllib.request` with `timeout`, validating HTTPS/HTTP scheme and parsing `info.version`.
  - `build_self_update_plan(...) -> SelfUpdatePlan` & `execute_self_update(plan, *, runner=subprocess.run) -> int`.
- **`src/spechatch/cli.py`:**
  - Add `self-update` subparser under `setup_sub` with `--dry-run`, `-y/--yes`, `--check`, and `--json`.
  - Dispatch `sub == "self-update"` in `_cmd_setup(...)` honoring `get_settings().timeout` / `--timeout`.
- **`src/spechatch/manpage.py` & `docs/cli-reference.md`:**
  - Update `"setup"` `CommandDoc` examples to include `spechatch setup self-update --dry-run`, and regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies (stdlib `urllib.request`, `importlib.metadata`, `subprocess`, `json`).
- Timeout sourced strictly via `load_settings()` (`SPECHATCH_TIMEOUT`) or CLI `--timeout`.
- Subprocess always invoked with list argv and `shell=False`.

## 3. Test Strategy

- **`tests/test_setup_self_update.py` (NEW):**
  - `test_detect_install_method_variants`: Unit tests `uv_tool`, `pipx`, `pip`, and `editable` (`direct_url.json`) detection.
  - `test_self_update_dry_run_no_subprocess`: Mocks PyPI newer version, runs `spechatch setup self-update --dry-run`, verifies exit `0`, plan output, post-upgrade hints, and 0 subprocess calls (`AC-1`).
  - `test_self_update_already_up_to_date`: Mocks same/older PyPI version, verifies exit `0` and up-to-date message (`AC-2`).
  - `test_self_update_check_exits_2_and_json`: Mocks newer PyPI version, runs `--check --json`, verifies exit `2` and valid JSON (`AC-3`).
  - `test_self_update_refuses_editable_checkout`: Mocks editable install + newer PyPI version, runs `--yes`, verifies exit `1`, 0 subprocess calls, and `git pull` / `uv sync` guidance (`AC-4`).
  - `test_self_update_yes_executes_upgrade_command`: Mocks `uv_tool` install + newer PyPI version + fake subprocess runner, verifies `["uv", "tool", "upgrade", "spechatch"]` called with `shell=False`, exit `0`, and post-upgrade hints (`AC-5`).
  - `test_self_update_network_error_exits_1`: Mocks `URLError`, verifies clean error message and exit `1`.
- **`tests/test_readme_docs.py`:** Verifies `docs/cli-reference.md` matches `spechatch man --markdown`.
