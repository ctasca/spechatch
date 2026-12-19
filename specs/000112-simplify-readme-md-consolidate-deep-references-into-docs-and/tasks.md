# 000112 — Atomic Tasks

- [x] **T1 — Consolidate Deep References into `docs/` (`docs/project-config-reference.md`, `docs/incubator-setup.md`):** Add the full `SPECHATCH_*` env var table to `docs/project-config-reference.md` and preserve the Incubator HTTP & SSE API table in `docs/incubator-setup.md`.
- [x] **T2 — Simplify `README.md` & Boost `pyproject.toml` SEO Keywords:** Rewrite `README.md` as a concise (~210–250 lines) landing page preserving the version badge and all PyPI-safe guide links, and expand `pyproject.toml` keywords.
- [x] **T3 — Update Doc-Guard Tests & Rules (`tests/test_readme_docs.py`, `.agents/rules/always-use-pydantic-settings.md`):** Point exhaustive CLI/env checks to `docs/` + `.env.example`, add README conciseness guard, and sync `.cursor/rules/`.
- [x] **T4 — Verify & Sync:** Run `spechatch verify`, bump minor version via `spechatch_version` MCP, regenerate `CHANGELOG.md`, sync `ROADMAP.md`, and run `make check` (after confirmation).
