# Tasks — 000069: Audience-Aware Roadmap Summary Reports (`spechatch roadmap summarize`)

- [x] **T-1:** Implement `src/spechatch/roadmap_summary.py` (models, filtering, prose excerpt extraction, and all 5 format renderers for both `engineering` and `stakeholders` audiences).
- [x] **T-2:** Wire `spechatch roadmap summarize` into `src/spechatch/cli.py`.
- [x] **T-3:** Update `src/spechatch/manpage.py`, regenerate `docs/cli-reference.md`, and update `README.md`.
- [x] **T-4:** Add comprehensive tests in `tests/test_roadmap_summarize.py` covering `AC-1` through `AC-5`.
- [x] **T-5:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
