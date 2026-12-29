# 000151 — Atomic Tasks

- [x] **T1 — Extract `cli/roadmap.py` and `cli/quality.py`:** Move all remaining `_cmd_*` handlers out of `cli/__init__.py` cleanly and route `cli_spinner` through `_cli_spinner`.
- [x] **T2 — Split `build_parser()` into `_parsers_core.py`, `_parsers_workflow.py`, `_parsers_ops.py`:** Partition subparser registration cleanly at top-level subparser boundaries so every CLI module is `< 1,500` lines and `cli/__init__.py` is `< 400` lines.
- [x] **T3 — Tighten regression test & verify all gates:** Assert every `src/spechatch/cli/*.py` file is `< 1,500` lines and `__init__.py` is `< 400` lines in `tests/test_cli_help_and_man.py`, then run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch verify`.
