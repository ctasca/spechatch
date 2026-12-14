# 000082 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/setup_summary.py` (NEW):**
  - `AgentItemStatus(BaseModel)`: `name`, `status`.
  - `SetupSummary(BaseModel)`: Structured, secret-free onboarding snapshot of the repository.
  - `collect_setup_summary(cwd, *, config_path=None, global_env=None, mcp_profile="full") -> SetupSummary`:
    - Uses `load_settings(cwd=cwd, global_env=global_env)` (strictly via `pydantic-settings`, never raw `os.environ`!).
    - Runs `scan_repository(cwd)` for detected languages/frameworks/package managers.
    - When `spechatch.project.yml` exists: loads `ProjectConfig`, checks `constitution_file`, `list_skills`, `list_rules`, `discover_specs`, `collect_decisions(..., status="active")`, and `.git/hooks/pre-commit` managed marker.
    - Sanitizes `settings.url` via `urllib.parse.urlsplit` to emit only `scheme://hostname[:port]` (never credentials or tokens) and records only booleans for `api_key_configured` and `database_url_configured`.
    - Reuses `render_mcp_snippet(profile=mcp_profile)` from `src/spechatch/wizard.py`.
  - `render_setup_summary_text(summary) -> str`
  - `render_setup_summary_markdown(summary) -> str`
  - `render_setup_summary_json(summary) -> str`
- **`src/spechatch/cli.py`:**
  - Register `summarize` subparser under `setup_sub` with `--format {text,markdown,json}`, `-o/--output PATH`, and `--profile {full,core}`.
  - Dispatch `sub == "summarize"` in `_cmd_setup(...)`.
- **`src/spechatch/manpage.py` & `docs/cli-reference.md`:**
  - Update `"setup"` `CommandDoc` description and examples to cover `spechatch setup summarize`, and regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies (stdlib `urllib.parse` + `json` + existing Pydantic models).
- Strictly read-only (writes only when `--output PATH` is explicitly passed).
- Never reads `SPECHATCH_*` env vars via `os.environ` — uses `load_settings()` from `src/spechatch/settings.py`.

## 3. Test Strategy

- **`tests/test_setup_summarize.py` (NEW):**
  - `test_setup_summarize_text_markdown_json`: Verifies all 3 formats on an initialized repo (`AC-1`).
  - `test_setup_summarize_never_leaks_secrets_or_db_credentials`: Populates `.spechatch/.env` with `API_KEY`, `DATABASE_URL` (with `user:pass`), `ADMIN_PASSWORD`, and credentialed `URL`, asserts zero leakage across all 3 formats while boolean flags are `True` and `incubator_url_host` strips credentials (`AC-2`).
  - `test_setup_summarize_output_file`: Verifies `--output nested/dir/setup.md` writes file cleanly (`AC-3`).
  - `test_setup_summarize_uninitialized_repo`: Verifies graceful `initialized: false` output and wizard hint in an uninitialized repo (`AC-4`).
  - `test_setup_summarize_mcp_profile_core`: Verifies `--profile core` updates the embedded MCP snippet (`AC-5`).
- **`tests/test_readme_docs.py`:** Confirms `docs/cli-reference.md` matches `spechatch man --markdown`.
