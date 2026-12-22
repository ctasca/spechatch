# 000120 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/agents.py`**
   - Add `spechatch-security`, `spechatch-triage`, and `spechatch-onboard` (`tier="core"`) to `SKILL_CATALOG` and `_render_skill()`.
2. **`src/spechatch/config.py`**
   - Append `"spechatch-security"`, `"spechatch-triage"`, and `"spechatch-onboard"` to `AgentsConfig.skills` default factory (14 core skills).
3. **`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`**
   - Add `skill.spechatch-security.body`, `skill.spechatch-triage.body`, and `skill.spechatch-onboard.body` across all 5 locale JSON files.
4. **Repo Sync & Docs**
   - Update `spechatch.project.yml`, `.gitignore`, run `uv run spechatch agents sync`, and update `docs/ai-agents-and-mcp.md`, `docs/getting-started.md`, `docs/methodology-and-philosophy.md`, and `docs/agent-security-and-prompt-injection.md`.
5. **Tests**
   - Update `tests/test_agent_catalog.py`, `tests/test_agents_sync.py`, and `tests/test_readme_docs.py`.

## 2. Data Contracts & Dependencies

- Zero new dependencies, zero MCP schema changes (`11` full / `5` core tools).
- Full backward compatibility for existing `tier="methodology"` skills.

## 3. Test Strategy

- `tests/test_agents_sync.py`: Verify all 3 new core skills across all 5 locales, managed markers, command references, and 14-skill default sync count.
- `tests/test_agent_catalog.py`: Verify 24 skills + 19 rule packs = 43 total bundled packs.
- `tests/test_i18n.py`: Verify 5-locale key and placeholder parity.
- `tests/test_readme_docs.py`: Verify `43 bundled packs` and core skill references in `docs/ai-agents-and-mcp.md`.
