---
id: '000027'
kind: spec
title: Shell Autocompletion for Zsh, Bash, and Fish
status: done
version: 0.26.0
authors:
- ctasca
created: '2026-11-30 14:25'
updated: '2026-11-30 14:44'
files:
  - src/spechatch/completion.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - README.md
tests:
  required: true
  files:
    - tests/test_completion.py
---

# 000027 — Shell Autocompletion for Zsh, Bash, and Fish

## 1. Intent & Problem

With 27 top-level CLI commands, nested subcommand groups (`admin`, `agents`, `create`, `epic`, `roadmap`, `rules`, `secret`, `skills`), and rich flags/choices (`--lang`, `--phase`, `--transport`, `--dir`, etc.), typing `spechatch` invocations from memory slows down day-to-day workflows.

This specification introduces a zero-dependency `spechatch completion <zsh|bash|fish> [--install] [--dir PATH]` command that introspects the live `argparse` tree from `build_parser()` to generate fast, native shell completion scripts — eliminating Python interpreter startup latency on every Tab press while staying automatically synchronized with the CLI.

## 2. Scope & Non-Goals

### In Scope
- **New module `src/spechatch/completion.py`:**
  - `SUPPORTED_SHELLS = ("zsh", "bash", "fish")`
  - `CompletionError` exception class.
  - `render_completion_script(parser, shell) -> str` generating native completion scripts for:
    - **zsh** (`#compdef spechatch`, `_spechatch` with command/subcommand descriptions, option flags, value choices, file/directory completion, and fast pure-shell spec ID completion).
    - **bash** (`complete -F _spechatch spechatch` with top-level commands, nested subcommands, option flags, value choices, file/directory completion, and fast pure-shell spec ID completion).
    - **fish** (`complete -c spechatch ...` with command/subcommand descriptions, option flags, value choices, and dynamic spec ID completion).
  - `default_completion_path(shell, base_dir=None) -> Path`:
    - `zsh`: `~/.zsh/completions/_spechatch`
    - `bash`: `~/.local/share/bash-completion/completions/spechatch`
    - `fish`: `~/.config/fish/completions/spechatch.fish`
  - `install_completion(parser, shell, target_dir=None) -> Path` writing the script and creating parent directories as needed.
- **CLI Wiring (`src/spechatch/cli.py`):**
  - Register `completion` under `LOCAL_COMMANDS` with arguments `shell` (`choices=("zsh", "bash", "fish")`), `--install`, and `--dir PATH`.
  - Default mode prints the script to `stdout` (suitable for `eval "$(spechatch completion zsh)"` / `eval "$(spechatch completion bash)"` / `spechatch completion fish | source`).
  - `--install` writes to the target directory and prints shell-specific activation guidance.
- **Documentation & Parity:**
  - Add `COMMAND_DOCS["completion"]` in `src/spechatch/manpage.py`.
  - Document `spechatch completion` in `README.md`.
- **Automated Tests (`tests/test_completion.py`):**
  - Verify all 3 shells generate valid scripts containing every registered top-level command, nested subcommands, key options, and explicit choices.
  - Run `zsh -n` and `bash -n` syntax checks when those binaries are available on `PATH`.
  - Verify `--install --dir <tmp_path>` writes the exact expected filename for each shell.

### Non-Goals
- Adding third-party runtime dependencies such as `argcomplete`.
- Modifying user shell rc files (`~/.zshrc`, `~/.bashrc`, `~/.config/fish/config.fish`) automatically.

## 3. Acceptance Criteria

- [x] `spechatch completion zsh`, `spechatch completion bash`, and `spechatch completion fish` exit `0` and emit valid native completion scripts covering 100% of registered top-level commands and nested subcommands.
- [x] Generated zsh and bash scripts pass `zsh -n` and `bash -n` syntax checks with zero errors.
- [x] `spechatch completion <shell> --install [--dir PATH]` writes `_spechatch` (zsh), `spechatch` (bash), or `spechatch.fish` (fish) and prints activation tips.
- [x] Value choices (`--lang`, `--phase`, `--transport`, `man <command>`, `new <kind>`) and pure-shell dynamic spec ID completions are emitted.
- [x] `COMMAND_DOCS`, `README.md`, and all existing tests (`test_cli_help_and_man.py`, `test_readme_docs.py`) pass with 0 issues.
