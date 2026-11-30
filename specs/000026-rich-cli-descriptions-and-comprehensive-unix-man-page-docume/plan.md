# 000026 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/manpage.py`**:
  - Define `@dataclass(frozen=True) class CommandDoc`:
    - `description: str`
    - `examples: tuple[tuple[str, str], ...]`
    - `exit_codes: tuple[tuple[str, str], ...]`
    - `files: tuple[tuple[str, str], ...] = ()`
    - `see_also: tuple[str, ...] = ()`
  - Define `COMMAND_DOCS: dict[str, CommandDoc]` covering all 26 top-level commands (`admin`, `agents`, `approve`, `bootstrap`, `claim`, `constitute`, `context`, `create`, `epic`, `healthcheck`, `init`, `install-hooks`, `man`, `mcp`, `new`, `ping`, `revise`, `roadmap`, `rules`, `secret`, `serve`, `skills`, `step`, `sync`, `test`, `verify`).
  - Update `render_root_manpage()` to include `.SH EXIT STATUS`, richer `.SH DESCRIPTION`, and broader `.SH EXAMPLES`.
  - Update `render_command_manpage()` to render `.SH DESCRIPTION` (from `COMMAND_DOCS`), `.SH EXAMPLES`, `.SH EXIT STATUS`, `.SH FILES` (when present), and `.SH SEE ALSO` (with `spechatch(1)` plus related `spechatch-<cmd>(1)` refs).
- **`src/spechatch/cli.py`**:
  - Wire `COMMAND_DOCS[cmd].description` onto every top-level subparser's `description` attribute in `build_parser()` (via a clean helper right alongside `_sort_subparsers_alphabetically`) so `spechatch <cmd> --help` automatically displays the same rich prose with zero duplication!
- **`tests/test_cli_help_and_man.py`**:
  - Add parity test asserting `set(COMMAND_DOCS.keys()) == _all_registered_commands(build_parser())` and every entry has `description`, `len(examples) >= 2`, and `len(exit_codes) >= 1`.
  - Assert every `spechatch man --raw <cmd>` contains `.SH EXAMPLES`, `.SH EXIT STATUS`, and `.SH SEE ALSO`, and every `spechatch <cmd> --help` includes its rich description.

## 2. Data Contracts & Dependencies

- Zero new dependencies.

## 3. Test Strategy

- `tests/test_cli_help_and_man.py`:
  - Full `COMMAND_DOCS` completeness & quality assertions across all 26 commands.
  - Root and per-command roff rendering checks (`.SH DESCRIPTION`, `.SH EXAMPLES`, `.SH EXIT STATUS`, `.SH SEE ALSO`).
  - Subcommand `--help` description verification.
