# Plan — 000030: Doctor Diagnostics and CLI Incubator Auto-Sync

## Architecture

1. **`src/spechatch/doctor.py`**:
   - Define `DoctorCheck` and `DoctorReport` Pydantic models.
   - Implement `run_doctor()` combining:
     - `load_project_config()`
     - `constitution_file` check
     - `verify_repository()`
     - `.git/hooks/pre-commit` managed-marker check
     - `list_skills()` + `list_rules()` drift check
     - secret store permission (`stat().st_mode & 0o777`) & `load_settings()` check
     - completion & manpage installation check
     - `IncubatorClient.health()` probe (unless `skip_remote=True`)
2. **`src/spechatch/cli.py`**:
   - Add `"doctor"` to `LOCAL_COMMANDS`, register `doctor` subparser, implement `_cmd_doctor()`.
   - Add `_resolve_cli_remote(args, settings) -> tuple[bool, bool]` and mutually exclusive `--remote` / `--local` flags on `new`, `promote`, `roadmap sync`, `step`, and `test`.
   - Wire graceful auto-sync fallback (`is_auto=True` → stderr warning + local continuation) into `_cmd_new`, `_cmd_promote`, `_cmd_roadmap`, `_cmd_step`, and `_cmd_test`.
3. **`src/spechatch/mcp_server.py`, `src/spechatch/manpage.py`, `README.md`**:
   - Add `doctor()` / `spechatch_doctor` tool, `COMMAND_DOCS["doctor"]`, and README docs.
4. **`tests/test_doctor_and_cli_auto_sync.py`**:
   - Unit & integration tests for `run_doctor()`, CLI `doctor --json --skip-remote --strict`, MCP `doctor()`, and CLI auto-sync + `--local` opt-out + offline graceful fallback across `new`, `promote`, `roadmap sync`, `step`, and `test run`.
