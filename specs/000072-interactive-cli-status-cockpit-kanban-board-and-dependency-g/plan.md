# Implementation Plan — 000072: Interactive CLI Status Cockpit (`spechatch status`)

## Architecture & Module Breakdown

1. **`src/spechatch/status_view.py` (new focused stdlib + Pydantic module):**
   - Typed models: `StatusHealth`, `StatusSummary`, `StatusSpecItem`, `StatusEpicGroup`, `StatusRemoteInfo`, `StatusSnapshot`.
   - `build_status_snapshot(config, cwd, *, epic_id=None, recent=5, remote_context=None, locale=None) -> StatusSnapshot`:
     - Discovers specs, detects Git branch (`git rev-parse --abbrev-ref HEAD`) & project version (`detect_project_version`), checks roadmap drift (`diff_roadmap`), checks agent compiler drift (`check_agent_compiler_drift`), collects `active` decisions (`collect_decisions`), computes blocked/ready dependency state, and builds epic groups + recently shipped list (sorted by SemVer/date).
   - Pure rendering functions (all supporting `color: bool` and `unicode_ui: bool`):
     - `render_status_cockpit(snapshot, *, color=False, unicode_ui=True) -> str`
     - `render_status_board(snapshot, *, color=False, unicode_ui=True) -> str`
     - `render_status_graph(snapshot, *, color=False, unicode_ui=True) -> str`

2. **`src/spechatch/cli.py`:**
   - Add `_cmd_status(args, cwd, *, global_env=None) -> int`.
   - Add `"status"` to `STANDALONE_COMMANDS`.
   - Wire `status` subparser (`--board` / `--graph` mutually exclusive, `--epic`, `--recent`, `--remote` / `--local` mutually exclusive, `--no-color`, `--json`) and dispatch in `run_cli()`.
   - Wrap optional `--remote` Incubator fetch in `cli_spinner(...)`.

3. **`src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`:**
   - Add `"status"` `CommandDoc` entry in `src/spechatch/manpage.py`.
   - Regenerate `docs/cli-reference.md` via `spechatch man --markdown -o docs/cli-reference.md`.
   - Document `spechatch status` in `README.md`.

4. **`tests/test_status_cli.py`:**
   - Comprehensive unit & CLI tests covering `AC-1` through `AC-5` (cockpit, board, graph with ready/blocked/done, JSON schema, empty repo, ASCII `cp1252` fallback, color suppression, `--remote` error & auto-sync graceful fallback).
