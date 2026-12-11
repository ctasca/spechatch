# Tasks — 000075: `ROADMAP.md` Architectural Decisions Ledger & `roadmap summarize`

- [x] **T-1:** Add localized roadmap decision keys to all 5 locale catalogs (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
- [x] **T-2:** Render the deterministic `## Architectural Decisions` active table + collapsible retired `<details>` block in `src/spechatch/roadmap.py`.
- [x] **T-3:** Surface in-window architectural decisions in `src/spechatch/roadmap_summary.py` (`markdown`, `html`, `json`, `text`).
- [x] **T-4:** Add comprehensive tests in `tests/test_roadmap_decisions.py` covering `AC-1`–`AC-4`.
- [x] **T-5:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
