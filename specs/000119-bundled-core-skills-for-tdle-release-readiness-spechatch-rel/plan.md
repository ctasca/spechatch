# 000119 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/agents.py`**
   - Add `CatalogEntry(name="spechatch-release", kind="skill", tier="core", ...)` and `CatalogEntry(name="spechatch-review", kind="skill", tier="core", ...)` to `SKILL_CATALOG`.
   - Include `"spechatch-release"` and `"spechatch-review"` in the localized core-skill tuple inside `_render_skill()` (which automatically passes `project`, `bump_cmd`, and `check_cmd` into `t(f"skill.{name}.body", ...)`).
2. **`src/spechatch/config.py`**
   - Append `"spechatch-release"` and `"spechatch-review"` to `AgentsConfig.skills` default factory.
3. **`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`**
   - Add `skill.spechatch-release.body` and `skill.spechatch-review.body` in all 5 locale catalogs, keeping identical placeholder tokens (`{{project}}`, `{{bump_cmd}}`) so `test_i18n.py` key-parity and placeholder-parity checks pass cleanly.
4. **Repository Configuration & Sync**
   - Add `"spechatch-release"` and `"spechatch-review"` to `agents.skills` in `spechatch.project.yml`.
   - Allowlist `!.agents/skills/spechatch-release/` and `!.agents/skills/spechatch-review/` in `.gitignore`.
   - Run `uv run spechatch agents sync` to materialize `.agents/skills/spechatch-release/SKILL.md` and `.agents/skills/spechatch-review/SKILL.md`.
5. **Documentation**
   - Update `docs/ai-agents-and-mcp.md` (core skills list & bundled pack count `36` → `38`), `docs/truth-driven-lifecycle-engineering.md` (reference `/spechatch-release` and `/spechatch-review`), and `README.md` (mention `/spechatch-review` and `/spechatch-release` in the Quickstart slash-command list, keeping `<= 320` lines).

## 2. Data Contracts & Dependencies

- **Zero new dependencies** and **zero MCP schema changes** (remains 11 full / 5 core tools).
- **Backward compatibility:** Existing `spechatch-code-review` (`tier="methodology"`) stays unchanged; existing `spechatch.project.yml` files continue to work without migration.

## 3. Test Strategy

- `tests/test_agents_sync.py`: Verify `spechatch-release` and `spechatch-review` render across all 5 locales with managed markers, expected CLI commands, and human release guardrails.
- `tests/test_agent_catalog.py`: Verify updated catalog counts and `tier="core"` classification.
- `tests/test_i18n.py`: Verify full key and placeholder parity across all 5 locale JSON files.
- `tests/test_readme_docs.py`: Update expected pack count (`38 bundled packs`) and assert both new core skills are documented in `docs/ai-agents-and-mcp.md`.
