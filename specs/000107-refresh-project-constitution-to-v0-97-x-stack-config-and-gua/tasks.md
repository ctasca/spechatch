# 000107 — Atomic Tasks

- [x] **T1 — Update Default Constitution Renderer & All 5 Locales (`src/spechatch/constitution.py`, `src/spechatch/locales/*.json`):** Add `{{decisions_dir}}` placeholder support and update `constitution.header` / `constitution.governance` across `en-US`, `it-IT`, `es-ES`, `fr-FR`, and `de-DE`.
- [x] **T2 — Refresh `specs/constitution.md`:** Update all 6 sections to match SpecHatch's v0.97.x stack, `spechatch.project.yml`, and active repository guardrails while keeping the document compact.
- [x] **T3 — Add Tests (`tests/test_constitution_sync.py`):** Cover starter template rendering across all 5 locales, custom template `{{decisions_dir}}` expansion, and SpecHatch `specs/constitution.md` ↔ `spechatch.project.yml` drift guard.
- [x] **T4 — Verify & Sync:** Run `spechatch_verify`, sync `specs/ROADMAP.md`, bump patch version, and run `make check` (after confirmation).
