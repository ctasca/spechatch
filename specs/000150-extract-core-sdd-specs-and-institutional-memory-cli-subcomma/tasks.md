# 000150 — Atomic Tasks

- [x] **T1 — Extract `src/spechatch/cli/specs.py`:** Move all core SDD spec lifecycle handlers cleanly and route `cli_spinner` through `_cli_spinner`.
- [x] **T2 — Extract `src/spechatch/cli/memory.py`:** Move constitution, links, decisions, lessons, and hatch handlers cleanly and re-export `_lesson_to_sync_payload` for `cli/__init__.py`.
- [x] **T3 — Prune `cli/__init__.py` & add regression test:** Remove unused imports from `cli/__init__.py`, add `< 1,500`-line check in `tests/test_cli_help_and_man.py`, and run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch verify`.
