# 000112 — Technical Plan

## 1. Architecture & Modules

- **`docs/project-config-reference.md`:**
  - Append a dedicated **Environment Variables (`SPECHATCH_*`)** section containing the complete table of all `SpechatchSettings` fields (matching `.env.example` and `SPECHATCH_AUTH_ENABLED=true` default).
- **`docs/incubator-setup.md`:**
  - Ensure the **Incubator HTTP & SSE API** endpoint reference table and Auth/RBAC summary from `README.md` are preserved cleanly in `docs/incubator-setup.md`.
- **`README.md`:**
  - Rewrite as a clean, welcoming ~210–250 line landing page: Hero + badges (keeping exact version badge) → Demo/Value pitch → 30-second Quickstart → Core Pillars → 10-Command Cheat Sheet → Documentation Guides Hub (`spechatch.dev/guides/` + PyPI-safe `github.com/.../docs/*.md`) → Optional Team Incubator → Contributing & License.
- **`pyproject.toml`:**
  - Expand `project.keywords` with high-intent PyPI SEO keywords.
- **`tests/test_readme_docs.py`:**
  - Update `test_readme_documents_all_cli_commands` to verify all CLI commands are documented in `docs/cli-reference.md`.
  - Update `test_readme_and_env_example_document_all_settings_vars` to verify all `SPECHATCH_*` settings vars are documented in `docs/project-config-reference.md` and `.env.example`.
  - Add a concise-README guard (`len(readme.splitlines()) <= 320`) alongside existing version badge and PyPI-safe guide link assertions.
- **`.agents/rules/always-use-pydantic-settings.md` (+ `.cursor/rules/` mirror):**
  - Update the sync reminder from `README.md` to `docs/project-config-reference.md` alongside `.env.example`.

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero CLI, MCP, or DB schema changes.
- Preserves `README.md` version badge format required by `src/spechatch/versioning.py`.

## 3. Test Strategy

- **`tests/test_readme_docs.py`:** Verifies AC-1, AC-2, AC-3, and AC-4.
- **`tests/test_versioning.py` + full `make check` + `spechatch verify`:** Verifies AC-5 (zero regressions across versioning, docs, and all tests).
