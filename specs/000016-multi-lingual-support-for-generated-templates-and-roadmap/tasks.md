# 000016 — Atomic Tasks

- [x] **T1 — i18n core & bundled locale catalogs (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`):** Add `src/spechatch/i18n.py` and `src/spechatch/locales/{__init__.py,en-US.json,es-ES.json,it-IT.json,fr-FR.json,de-DE.json}` with BCP 47 normalization, shorthand aliases, precedence resolution, cached loading, and `en-US` fallback.
- [x] **T2 — Config & Settings (`locale` & `SPECHATCH_LOCALE`):** Add validated `locale` to `ProjectConfig` (`src/spechatch/config.py`) and `locale` (`SPECHATCH_LOCALE`) to `SpechatchSettings` (`src/spechatch/settings.py`).
- [x] **T3 — Localize templates, constitution, blueprint, roadmap, and CLI:** Wire resolved locale through `templates.py`, `constitution.py`, `blueprint.py`, `roadmap.py`, `verify.py`, and `cli.py` (`--lang` global & `init` flag), preserving custom template overrides and canonical English frontmatter/statuses.
- [x] **T4 — Tests & docs:** Add comprehensive `tests/test_i18n.py` (catalog parity, fallback, precedence, rendering across all 5 locales, CLI integration), update `.env.example` and `README.md`, and sync `specs/ROADMAP.md`.
