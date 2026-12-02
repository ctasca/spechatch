# 000026 — Atomic Tasks

- [x] **T1 — Build `COMMAND_DOCS` and enrich `src/spechatch/manpage.py`:** Add `CommandDoc` entries (descriptions, examples, exit codes, files, see_also) for all 26 CLI commands and render `.SH EXAMPLES`, `.SH EXIT STATUS`, `.SH FILES`, and `.SH SEE ALSO` in root and per-command man pages.
- [x] **T2 — Wire rich descriptions into `src/spechatch/cli.py`:** Attach `COMMAND_DOCS` descriptions to every top-level subparser in `build_parser()` so `spechatch <cmd> --help` displays full context.
- [x] **T3 — Expand `tests/test_cli_help_and_man.py` & verify:** Enforce 100% `COMMAND_DOCS` parity across all registered CLI commands and verify with `make sh-verify`.
