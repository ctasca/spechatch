# Tasks — 000092: `spechatch understand` & Core `spechatch-understand` Skill

- [x] **T-1:** Implement `src/spechatch/understand.py` (`UnderstandingReport`, spec/epic parsing, AC `THEN` extraction, Git commit/numstat forensics, `hatch.py` code surface reuse, test counting, and `technical`/`non-technical` renderers for `text`, `markdown`, `json`).
- [x] **T-2:** Wire `spechatch understand <ID>` subcommand in `src/spechatch/cli.py` and document it in `src/spechatch/manpage.py`, `docs/cli-reference.md`, and `README.md`.
- [x] **T-3:** Register `spechatch-understand` as a `core` skill in `src/spechatch/agents.py` (all 5 locales) and `AgentsConfig.skills` in `src/spechatch/config.py`; add it to `spechatch.project.yml` and run `spechatch agents sync`.
- [x] **T-4:** Add comprehensive tests in `tests/test_understand.py` and update core skill sync tests in `tests/test_agents_sync.py` (and any affected default-skill count assertions).
- [x] **T-5:** Verify with `make check`, `spechatch verify`, roadmap sync, and Incubator sync before merging.
