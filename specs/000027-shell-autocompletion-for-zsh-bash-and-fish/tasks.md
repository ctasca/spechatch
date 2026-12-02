# Tasks — 000027: Shell Autocompletion for Zsh, Bash, and Fish

- [x] Implement `src/spechatch/completion.py` (parser introspection + zsh/bash/fish generators + installer)
- [x] Wire `spechatch completion <zsh|bash|fish> [--install] [--dir PATH]` in `src/spechatch/cli.py`
- [x] Add `COMMAND_DOCS["completion"]` in `src/spechatch/manpage.py`
- [x] Document `spechatch completion` in `README.md`
- [x] Add comprehensive unit & shell-syntax tests in `tests/test_completion.py`
