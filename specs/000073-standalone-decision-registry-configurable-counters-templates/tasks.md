# Tasks — 000073: Standalone Decision Registry, Configurable Counters, Templates & Anti-Rot Verification

- [x] **T-1:** Add `paths.decisions_dir` and `counters.decision` defaults/helpers to `src/spechatch/config.py` (and wire into `init` / `config`).
- [x] **T-2:** Add 5-locale built-in `decision.md` templates in `src/spechatch/i18n.py` & `src/spechatch/templates.py` (with `.spechatch/templates/decision.md` override and `spechatch inspect` support).
- [x] **T-3:** Upgrade `src/spechatch/decisions.py` with standalone `DEC-*.md` read/write, unified collector (standalone + inline), strict counter-format validation, `deprecate`, `show`/matched-files helper, and stale-scope + referential integrity checks.
- [x] **T-4:** Wire unified decision collector & anti-rot checks into `src/spechatch/verify.py`, `src/spechatch/validator.py`, `src/spechatch/doctor.py`, `src/spechatch/status_view.py`, `src/spechatch/mcp_server.py`, and `src/spechatch/cli.py`.
- [x] **T-5:** Update `src/spechatch/manpage.py`, regenerate `docs/cli-reference.md`, update `README.md`, and expand `tests/test_decisions.py` to cover `AC-1`–`AC-6`.
- [x] **T-6:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
