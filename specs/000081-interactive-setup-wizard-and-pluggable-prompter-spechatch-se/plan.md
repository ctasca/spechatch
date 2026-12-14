# 000081 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/wizard.py` (NEW):**
  - `WizardPrompter` (`typing.Protocol`): `text`, `secret`, `confirm`, `select`, `multi_select`.
  - `StdlibAnsiPrompter`: Pure stdlib implementation supporting `NO_COLOR`, TTY detection, `getpass.getpass` for `secret()`, numbered `select()` and comma-separated `multi_select()` (`all` / `none` / `1,3`), and injectable `input_stream` / `output_stream` for testing.
  - `DefaultsPrompter`: Returns defaults immediately for `--yes` non-interactive execution.
  - `WizardAction(BaseModel)` & `WizardResult(BaseModel)`: Structured result recording every performed or planned action (`step`, `action`, `detail`, `applied`).
  - `render_mcp_snippet(profile: str = "full") -> str`: Renders clean copy-paste MCP JSON config for `spechatch mcp` (`--profile core` or default `full`).
  - `run_setup_wizard(cwd, *, prompter, dry_run=False, yes=False, lang=None, global_env=None, output=None) -> WizardResult`: Orchestrates the 7 steps cleanly using existing `scanner.scan_repo`, `config.build_scanned_config` / `render_project_config_yaml`, `constitution.render_constitution`, `agents.sync_skills` / `sync_rules`, `agent_compiler.compile_all_targets` / `import_brownfield_agents`, `hooks.install_git_hook`, `secrets.put_secret`, and `doctor.run_doctor`.
- **`src/spechatch/cli.py`:**
  - Add `"setup"` to `LOCAL_COMMANDS`.
  - Register `setup` subparser with `wizard` subcommand (and allow `--yes`, `--dry-run`, `--lang` on both `setup` and `setup wizard`).
  - Add `_cmd_setup(...)` handler with TTY check, `KeyboardInterrupt` handling (`130`), and clean exit codes.
- **`src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`:**
  - Document `setup` in `manpage.py` command descriptions, regenerate `docs/cli-reference.md`, and add `spechatch setup` to `README.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies in `pyproject.toml` (pure Python 3.11+ stdlib + existing `pydantic` / `pyyaml`).
- Secrets stored via `spechatch.secrets.put_secret(...)` (global or local `.env` with `0600` permissions and `.gitignore`), never in `spechatch.project.yml`.
- All environment reads continue to use `get_settings()` from `src/spechatch/settings.py`.

## 3. Test Strategy

- **`tests/test_setup_wizard.py` (NEW):**
  - `test_setup_wizard_yes_scaffolds_repo_and_passes_doctor`: End-to-end `spechatch setup --yes` in a temp Git repo (`AC-1`).
  - `test_setup_wizard_dry_run_writes_zero_files`: Verifies `--dry-run --yes` prints plan and creates 0 files (`AC-2`).
  - `test_setup_wizard_incubator_secrets_stored_and_redacted`: Uses a scripted `WizardPrompter` opting into Incubator (`URL`, `DATABASE_URL`, `API_KEY`, `INCUBATOR_AUTO_SYNC`), verifying secrets land in `.spechatch/.env`, never in `spechatch.project.yml`, and are never echoed in plaintext (`AC-3`).
  - `test_setup_wizard_non_tty_fails_fast`: Invokes CLI with non-TTY `stdin` without `--yes`, asserts exit code `1` and helpful message (`AC-4`).
  - `test_setup_wizard_idempotent_rerun`: Runs `spechatch setup wizard --yes` twice and verifies existing config/specs remain intact (`AC-5`).
  - `test_stdlib_prompter_select_multiselect_and_validation`: Unit tests `StdlibAnsiPrompter` with scripted `StringIO` inputs (defaults, `all`, `none`, invalid retry).
  - `test_setup_wizard_compiler_and_brownfield_import`: Verifies enabling Universal Agent Compiler + brownfield import through scripted prompter.
- **`tests/test_readme_docs.py`:** Verifies `setup` is documented in `README.md` and `docs/cli-reference.md` matches `spechatch man --markdown`.
