# Plan — 000027: Shell Autocompletion for Zsh, Bash, and Fish

## Architecture

1. **Parser Introspection (`src/spechatch/completion.py`):**
   - Extract a normalized `CommandSpec` tree from `build_parser()` (global options, top-level commands + help text, nested subparsers + help text, and per-command `OptionSpec` list with flags, takes-value, choices, file/dir hints, and help text).
   - Special-case `test`'s virtual subcommands (`run`, `ingest`), `man`'s command-name positional argument, `new`'s `kind` positional argument, and spec-ID positional/option arguments (`step`, `approve`, `revise`, `claim`, `test`, `epic status|next`, `context --spec`, `new --epic`).
   - Emit clean, properly escaped shell scripts for:
     - **zsh**: `#compdef spechatch`, `_spechatch_spec_ids` / `_spechatch_epic_ids` pure-shell helpers scanning `specs/`, `_arguments` + `_describe` per command/subcommand.
     - **bash**: `_spechatch_spec_ids` / `_spechatch_epic_ids` pure-shell helpers, `COMPREPLY=( $(compgen -W ... -- "$cur") )` dispatch on command/subcommand/previous flag.
     - **fish**: `__spechatch_spec_ids` / `__spechatch_epic_ids` helpers, `complete -c spechatch -f` rules guarded by `__fish_use_subcommand` and `__fish_seen_subcommand_from`.

2. **CLI & Docs Integration:**
   - Add `"completion"` to `LOCAL_COMMANDS` in `src/spechatch/cli.py`, register the `completion` subparser, and wire `_cmd_completion()`.
   - Add `COMMAND_DOCS["completion"]` in `src/spechatch/manpage.py`.
   - Document `spechatch completion` in `README.md`.

3. **Verification (`tests/test_completion.py`):**
   - Assert every registered command & nested subcommand appears in zsh, bash, and fish outputs.
   - Syntax-check generated zsh and bash scripts using `zsh -n` and `bash -n`.
   - Verify `--install --dir` writes the exact files for all 3 shells.
