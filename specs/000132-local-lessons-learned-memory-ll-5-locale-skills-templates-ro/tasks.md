# 000132 — Atomic Tasks

- [x] **T1 — Config, `LessonRecord` model & `src/spechatch/lessons.py` core:** Add `paths.lessons_dir` / `resolved_lessons_dir()` in `config.py`, localized `render_lesson_document()` in `templates.py` (5 locales), and full `lessons.py` CRUD, `scope:` matching, dead-scope check, and `promote` logic.
- [x] **T2 — CLI `spechatch lessons` subcommands:** Wire `spechatch lessons add|list|show|retire|promote` in `src/spechatch/cli.py` with `--json` and confirmation/`--yes` guardrail on `promote`.
- [x] **T3 — Surface in `spechatch_context`, `search`, `verify`, and `ROADMAP.md`:** Integrate `LL-*` into `mcp_server.py` (0 new tools), `search.py` (`kind="lesson"`), `verify.py` (scoped reminders + `dead_lesson_scope`), and `roadmap.py` (compact active lessons section).
- [x] **T4 — Live Spec Board **Lessons** tab (`--local` & shared UI):** Add `lessons` payload + fingerprint in `board_local.py` and the `Lessons` view in `routes_board.py`, `board.js`, and `board.css`.
- [x] **T5 — 5-Locale bundled skills & `.md` generators:** Add `spechatch-lessons` skill and update `spechatch-context`, `spechatch-triage`, `spechatch-review`, `spechatch-driven-development` across all 5 locales in `agents_market.py`; update `constitution.py` and `agent_compiler.py`; sync `.agents/skills/`.
- [x] **T6 — Comprehensive unit & integration tests:** Add `tests/test_lessons.py` and extend `tests/test_board_local.py`, `tests/test_mcp_server.py`, and `tests/test_agents_market.py`.
- [x] **T7 — Quality gates & verification:** Run `make format`, `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)`.
