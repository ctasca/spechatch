# 000091 — Atomic Tasks

- [x] **T1 — Wire brownfield hatch prompt into `src/spechatch/wizard.py`:** Add `brownfield_candidates_found` / `hatched_specs_count` to `WizardResult`, optional confirm prompt when `0` specs exist, and tip when declined.
- [x] **T2 — Wire brownfield hint into `src/spechatch/setup_summary.py`:** Add `brownfield_candidates_count` to `SetupSummary` and render `spechatch hatch` tip in text and markdown when `specs_total == 0`.
- [x] **T3 — Update bundled SDD skill & Getting Started docs (`src/spechatch/agents.py`, `.agents/`, `docs/getting-started.md`):** Document brownfield `spechatch hatch` workflow and sync local skills.
- [x] **T4 — Add regression tests (`tests/test_setup_wizard.py`, `tests/test_setup_summarize.py`, `tests/test_agents_sync.py`):** Cover AC-1 through AC-4.
- [x] **T5 — Finalize `000091` & complete Epic `E-0006`:** Mark `000091` and `E-0006` `done`, bump `0.82.0` → `0.83.0`, run MCP `spechatch_roadmap_sync` & `spechatch_test_run`, run `make check` and `spechatch verify`, and merge into local `develop` with `(spec 000091, v0.83.0)` / `(v0.83.0)`.
