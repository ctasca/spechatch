# Tasks — 000070: First-Class Architectural Decision Memory

- [x] **T-1:** Implement `src/spechatch/decisions.py` (`DecisionRecord`, `DecisionEntry`, frontmatter parsing, `next_decision_id`, `collect_decisions`, integrity validation, `add_decision_to_spec`, `supersede_decision_in_specs`).
- [x] **T-2:** Wire `decisions` field into `SpecRecord` and `discover_specs()` in `src/spechatch/specs.py`.
- [x] **T-3:** Surface `active_decisions` (with `matches_spec_scope` sorting) in `SpechatchMCPToolset.context()` in `src/spechatch/mcp_server.py`.
- [x] **T-4:** Add decision integrity checks and non-blocking staged-scope warnings to `src/spechatch/verify.py`.
- [x] **T-5:** Wire `spechatch decisions {list,add,supersede}` in `src/spechatch/cli.py`, plus completion (`src/spechatch/completion.py`), `src/spechatch/manpage.py`, `docs/cli-reference.md`, and `README.md`.
- [x] **T-6:** Add comprehensive test suite in `tests/test_decisions.py` covering `AC-1` through `AC-6`, then verify with `make check` and `spechatch verify`.
