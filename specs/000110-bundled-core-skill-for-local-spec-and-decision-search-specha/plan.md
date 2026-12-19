# 000110 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/agents.py`:**
  - Add `SkillCatalogEntry(name="spechatch-search", category="core", ...)` to `SKILL_CATALOG`.
  - Wire `"spechatch-search"` in `render_skill` to render `t("skill.spechatch-search.body", active_locale, project=config.project)` with standard frontmatter and managed marker.
- **`src/spechatch/config.py`:**
  - Add `"spechatch-search"` to `_default_agent_skills()` / `AgentsConfig.skills` default list.
- **`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`:**
  - Add `"skill.spechatch-search.body"` in all 5 locales with exact CLI flags (`spechatch search`, `--kind`, `--status`, `--epic`, `--section`, `--limit`, `--json`) and MCP `spechatch_context(query=...)` guidance.
- **Repo Sync & Docs:**
  - Add `spechatch-search` under `agents.skills` in `spechatch.project.yml` and run `uv run spechatch skills sync` to generate `.agents/skills/spechatch-search/SKILL.md`.
  - Document `spechatch-search` in `README.md` and `docs/ai-agents-and-mcp.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero CLI flag or MCP schema changes.
- Additive core skill entry in `SKILL_CATALOG` and `AgentsConfig.skills`.

## 3. Test Strategy

- **`tests/test_agent_catalog.py`:** Add `test_spechatch_search_core_skill_all_locales_and_sync` (mirroring `spechatch-ask` test) verifying AC-1, AC-2, AC-3.
- **`tests/test_i18n.py`, `tests/test_readme_docs.py`, `tests/test_mcp_server.py`:** Verify locale parity, docs integrity, and unchanged MCP schema footprint (AC-4).
