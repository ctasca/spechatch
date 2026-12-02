# 000017 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/cli.py`**:
  - Define canonical group constants:
    - `LOCAL_COMMANDS: frozenset[str]` (`agents`, `constitute`, `create`, `init`, `install-hooks`, `man`, `new`, `roadmap`, `rules`, `secret`, `skills`, `step`, `test`, `verify`)
    - `INCUBATOR_COMMANDS: frozenset[str]` (`admin`, `approve`, `bootstrap`, `claim`, `context`, `epic`, `revise`, `serve`, `sync`)
  - Implement a custom `argparse.HelpFormatter` subclass (`_GroupedCommandHelpFormatter`) used on the root parser that renders the `_SubParsersAction` choices split into two labeled sections (`Local SDD Commands:` and `Incubator & Team Commands (optional):`), sorted alphabetically within each section.
  - Register the `man` subcommand on `build_parser()`:
    - `command` (optional positional `nargs="?"`, default `None`)
    - `--raw` (mutually exclusive with `--install`) — print raw roff to stdout
    - `--install` (mutually exclusive with `--raw`) — install `spechatch.1` + `spechatch-<cmd>.1` pages
    - `--dir` (optional path, default `~/.local/share/man/man1`)
  - Implement `_cmd_man(args, parser)` delegating to `src/spechatch/manpage.py`.
- **`src/spechatch/manpage.py`** (new module):
  - `ManPageError(Exception)` for invalid commands or I/O failures.
  - `_roff_escape(text: str) -> str`: safely escapes backslashes, hyphens, and leading macro dots/quotes.
  - `render_root_manpage(parser: argparse.ArgumentParser, *, version: str, local_commands: frozenset[str], incubator_commands: frozenset[str], today: date | None = None) -> str`:
    - Generates `spechatch(1)` with `.TH`, `NAME`, `SYNOPSIS`, `DESCRIPTION`, `OPTIONS`, grouped `COMMANDS` (`Local SDD Commands` and `Incubator & Team Commands (optional)`), `ENVIRONMENT` (derived dynamically from `SpechatchSettings.model_fields`), `FILES`, `EXAMPLES`, and `SEE ALSO`.
  - `render_command_manpage(parser: argparse.ArgumentParser, command: str, *, version: str, today: date | None = None) -> str`:
    - Introspects the target subparser (`argparse.ArgumentParser`) to generate `spechatch-<command>(1)` with `NAME`, `SYNOPSIS`, `DESCRIPTION`, `SUBCOMMANDS` (if nested subparsers exist), `OPTIONS` / `ARGUMENTS`, `ENVIRONMENT`, and `SEE ALSO`.
  - `install_manpages(parser: argparse.ArgumentParser, target_dir: Path, *, version: str, local_commands: frozenset[str], incubator_commands: frozenset[str]) -> list[Path]`:
    - Writes `spechatch.1` and `spechatch-<cmd>.1` for every registered top-level command into `target_dir`.
  - `view_manpage(roff_content: str, *, page_name: str = "spechatch.1") -> int`:
    - Writes `roff_content` to a temporary `.1` file and invokes `man <tmpfile>` via `subprocess.run` (checking `shutil.which("man")` first; falls back cleanly to printing stdout if unavailable).
- **`README.md`**:
  - Document `spechatch man [COMMAND] [--raw | --install [--dir PATH]]` under Project & Agent Setup (or CLI Reference).

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies (uses Python stdlib `argparse`, `datetime`, `pathlib`, `shutil`, `subprocess`, `tempfile`).
- `LOCAL_COMMANDS | INCUBATOR_COMMANDS` must exactly equal the set of top-level subcommands in `build_parser()` (enforced by unit test).
- `ENVIRONMENT` section dynamically enumerates `SPECHATCH_*` fields from `SpechatchSettings`.

## 3. Test Strategy

- `tests/test_cli_help_and_man.py`:
  - Root `--help` contains both `"Local SDD Commands"` and `"Incubator & Team Commands (optional)"` headers, with commands sorted alphabetically inside each group and `LOCAL_COMMANDS` / `INCUBATOR_COMMANDS` partitioning all registered commands with zero overlap and zero omissions.
  - `spechatch man --raw` renders valid roff (`spechatch(1)`) containing all required sections and all `SPECHATCH_*` env vars from `SpechatchSettings`.
  - `spechatch man --raw <cmd>` succeeds for **every** registered top-level command (including nested subcommand groups like `secret`, `roadmap`, `test`, `admin`, `epic`, `create`).
  - `spechatch man --raw nonexistent` exits with code `1` and clear error message.
  - `spechatch man --install --dir <tmp_path>` installs `spechatch.1` + every `spechatch-<cmd>.1` file cleanly.
  - `spechatch man` invokes `man` via `subprocess.run` (mocked in tests) and falls back cleanly when `shutil.which("man")` returns `None`.
- `tests/test_readme_docs.py`:
  - Verifies `man` command is documented in `README.md`.
