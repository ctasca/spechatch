# Tasks — 000029: Out-of-the-Box Optional Skills and Rules Catalog

- [x] Add localized `agent_packs` entries across all 5 locale catalogs (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`)
- [x] Add `CatalogEntry`, `SKILL_CATALOG`, `RULE_PACK_CATALOG`, localized renderers, and `add/remove` helpers in `src/spechatch/agents.py`
- [x] Add `recommended_rule_packs()` and `--auto-packs` / `--packs` support in `src/spechatch/scanner.py` and `src/spechatch/cli.py`
- [x] Wire `catalog`, `add`, and `remove` subcommands on `agents`, `skills`, and `rules` in `src/spechatch/cli.py`
- [x] Update `COMMAND_DOCS` in `src/spechatch/manpage.py` and `README.md`
- [x] Add comprehensive unit & integration tests in `tests/test_agent_catalog.py`
