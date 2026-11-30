# 000017 — Atomic Tasks

- [x] **T1 — Grouped `--help` formatter:** Define `LOCAL_COMMANDS` and `INCUBATOR_COMMANDS` in `src/spechatch/cli.py` and implement `_GroupedCommandHelpFormatter` so `spechatch --help` groups commands into Local SDD vs. Incubator & Team (optional), alphabetically sorted within each group.
- [x] **T2 — Unix man page generator (`src/spechatch/manpage.py`):** Implement roff escaping, `render_root_manpage()`, `render_command_manpage()`, `install_manpages()`, and `view_manpage()` deriving content dynamically from `build_parser()` and `SpechatchSettings`.
- [x] **T3 — Wire `spechatch man` CLI command:** Add `spechatch man [command] [--raw | --install [--dir PATH]]` to `build_parser()` and `run_cli()` in `src/spechatch/cli.py`.
- [x] **T4 — Tests & docs:** Add `tests/test_cli_help_and_man.py`, update `README.md` with `spechatch man`, and verify with `spechatch test` and `spechatch verify`.
