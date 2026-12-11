# Plan — 000076: Interactive Decision Wizard, Scope File Picker & Shell Autocompletion

## Architecture & Module Changes

1. **`src/spechatch/decisions_wizard.py` (NEW)**:
   - Zero-dependency interactive wizard (`run_decision_wizard(cwd, specs, *, input_fn=input, output_fn=print, ...)`) returning a typed `WizardDecisionInput` dataclass (`choice`, `rejected`, `reason`, `specs`, `scope`, `confirmed`).
   - `?keyword` repo file/directory search helper (`search_repo_paths(cwd, keyword, limit=20)`) with numbered selection parsing (`1,3`).
   - Live glob preview using `find_matching_repo_files([pat], cwd)` with `⚠ Matches 0 files — keep anyway? [y/N]`.
   - Optional POSIX `readline` file-path Tab-completer scoped to the `Scope` prompt (cleanly restored on exit; no-op on Windows/non-TTY).
2. **`src/spechatch/cli.py`**:
   - Make `--choice` and `--reason` optional on `decisions add` and add `-i` / `--interactive` flag.
   - If `-i` is passed, or if `--choice`/`--reason` are omitted in a TTY, launch `run_decision_wizard(...)`; otherwise print clear usage error and exit `1`.
3. **`src/spechatch/completion.py`**:
   - Wire `decisions show|supersede|deprecate` positional args and `--by` to live discovered `DEC-*` IDs, `--spec`/`--specs` to live spec IDs, and `--scope`/`--file` to workspace file paths.
4. **`src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`**:
   - Document `spechatch decisions add -i` and regenerate `docs/cli-reference.md`.
5. **`tests/test_decisions_wizard.py`**:
   - Cover interactive creation, `?keyword` numbered file selection, 0-match discard vs keep, non-TTY fail-fast, and `spechatch __complete` for decision IDs, spec IDs, and scope paths.
