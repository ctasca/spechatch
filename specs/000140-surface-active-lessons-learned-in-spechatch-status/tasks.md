# 000140 — Atomic Tasks

- [x] **T1 — Extend `StatusHealth` and `StatusSnapshot`:** Collect active `LL-*` lessons and parse errors via `collect_lessons()` in `src/spechatch/status_view.py`.
- [x] **T2 — Render active lessons in cockpit:** Add `Lessons: <N> active` to the Health bar and the `ACTIVE LESSONS LEARNED (<N>)` section to `render_status_cockpit()` in `src/spechatch/status_view.py`.
- [x] **T3 — Tests & verification:** Add test coverage in `tests/test_status_cli.py` for AC-1..AC-4; run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
