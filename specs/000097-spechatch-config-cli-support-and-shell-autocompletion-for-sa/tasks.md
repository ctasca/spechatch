# 000097 — Atomic Tasks

- [x] **T1 — Add `list_config_schema_keys()` and verify `sandbox.*` unset/validation in `src/spechatch/config_ops.py`:** Recursively enumerate canonical `ProjectConfig` dot-paths (including `sandbox.*` and `sandbox.network.*`) and confirm `set`, `add`, `remove`, `unset`, and `validate` handle all `sandbox.*` types cleanly.
- [x] **T2 — Add `config_key` and `sandbox --target` completions in `src/spechatch/completion.py`:** Wire `config_key` positional completion for `config get|set|add|remove|unset` and `--target` choices completion for `sandbox compile|sync` across `zsh`, `bash`, `fish`, and `powershell`.
- [x] **T3 — Add `sandbox.*` config CLI and completion tests (`tests/test_config_cli.py`, `tests/test_completion.py`):** Cover `AC-1` through `AC-5` and edge cases.
- [x] **T4 — Verify quality gates and sync roadmap:** Run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
