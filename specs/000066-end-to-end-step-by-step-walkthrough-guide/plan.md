# Plan — 000066: End-to-End Step-by-Step Walkthrough Guide

1. Author `docs/step-by-step-guide.md` with a Mermaid overview diagram, a realistic end-to-end feature walkthrough ("Add API Rate Limiting"), 8 progressive stages, expected outputs, and troubleshooting/pitfall callouts.
2. Add prominent links to `docs/step-by-step-guide.md` in `README.md` (Documentation links) and `docs/getting-started.md` (header navigation).
3. Add a doc-integrity test `test_step_by_step_guide_exists_and_covers_lifecycle` in `tests/test_readme_docs.py`.
4. Wire `step-by-step-guide.md` into the companion Astro Starlight docs site (`/Users/carlo.tasca/spechatch-site/scripts/sync-docs.mjs` and `astro.config.mjs`) and verify `npm run sync-docs && npm run build`.
5. Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
