# Tasks — 000076: Interactive Decision Wizard, Scope File Picker & Shell Autocompletion

- [x] **T-1:** Implement zero-dependency `src/spechatch/decisions_wizard.py` (`run_decision_wizard`, `?keyword` repo search, live glob preview, POSIX `readline` path completion).
- [x] **T-2:** Wire `-i` / `--interactive` and TTY auto-launch into `spechatch decisions add` in `src/spechatch/cli.py` (with non-TTY fail-fast).
- [x] **T-3:** Wire live `DEC-*`, spec ID, and repo path completion into `src/spechatch/completion.py`.
- [x] **T-4:** Update `src/spechatch/manpage.py`, regenerate `docs/cli-reference.md`, update `README.md`, and add `tests/test_decisions_wizard.py` covering `AC-1`–`AC-4`.
- [x] **T-5:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
