# Plan — 000034: Bundled Acceptance Criteria Rule Pack

1. Add `rule.acceptance-criteria.body` to all 5 locale files (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
2. Register `acceptance-criteria` in `RULE_PACK_CATALOG` and wire it in `render_rule_pack()` in `src/spechatch/agents.py`.
3. Enable `acceptance-criteria` in `spechatch.project.yml` and sync rules via `uv run --all-extras spechatch agents sync`.
4. Update `README.md` (catalog count + table row) and `tests/test_agent_catalog.py`.
5. Run `make format`, `make test`, `make typecheck`, and verify.
