# 000049 — Plan

1. **Catalog Registration (`src/spechatch/agents.py`)**:
   - Add `spechatch-domain-driven-design` (`tier="methodology"`) to `SKILL_CATALOG`.
   - Add `domain-driven-design` (`tier="methodology"`) to `RULE_PACK_CATALOG`.
2. **Localized Templates (`src/spechatch/locales/{en-US,es-ES,it-IT,fr-FR,de-DE}.json`)**:
   - Add `skill.spechatch-domain-driven-design.body` (comprehensive Strategic + Tactical DDD + Event Storming + SDD workflow guide) and `rule.domain-driven-design.body` (concise always-on DDD guardrails) to all 5 locale files.
3. **Docs & Tests**:
   - Update `README.md` and `docs/ai-agents-and-mcp.md` (31 bundled packs: 12 skills + 19 rule packs).
   - Extend `tests/test_agent_catalog.py` to assert `spechatch-domain-driven-design` & `domain-driven-design` sync cleanly across targets and locales.
