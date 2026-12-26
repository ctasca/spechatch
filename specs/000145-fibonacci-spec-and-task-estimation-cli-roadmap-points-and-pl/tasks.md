# 000145 — Atomic Tasks

- [x] **T1 — Add `estimate` frontmatter & `tasks.md` point parser:** Update `SpecFrontmatter` and `SpecRecord` in `src/spechatch/specs.py` with strict Fibonacci validation and task point extraction.
- [x] **T2 — Implement `src/spechatch/estimate.py` & CLI:** Add `spechatch estimate` (`<id> <points>`, `--from-tasks`, `calibrate`, `clear`) in `src/spechatch/cli.py` and `src/spechatch/manpage.py`.
- [x] **T3 — Conditional `Points` column in `ROADMAP.md`:** Update `src/spechatch/roadmap.py` and all 5 locale catalogs (`roadmap.col.points`) with Epic roll-up.
- [x] **T4 — Add 5-locale `spechatch-planning-poker` methodology skill:** Register in `src/spechatch/agents.py`, add 5-locale bodies, enable in `spechatch.project.yml`, whitelist in `.gitignore` (`LL-0002`), and sync.
- [x] **T5 — Add tests & update docs:** Create `tests/test_estimate.py`, update `tests/test_agent_catalog.py` and `docs/cli-reference.md`, and verify all quality gates.
