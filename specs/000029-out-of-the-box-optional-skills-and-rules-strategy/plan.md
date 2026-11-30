# Plan — 000029: Out-of-the-Box Optional Skills and Rules Catalog

## Architecture

1. **Localization Catalogs (`src/spechatch/locales/{en-US,es-ES,it-IT,fr-FR,de-DE}.json`):**
   - Add an `agent_packs` section to all 5 locale JSON files containing localized titles, intro paragraphs, and bullet lists for the 4 Tier 1 skills (`spechatch-code-review`, `spechatch-bug-triage`, `spechatch-safe-refactor`, `spechatch-security-review`) and 9 Tier 1/2 rule packs (`conventional-commits`, `tdd-first`, `security-hygiene`, `sql-migrations`, `docs-sync`, `python-uv`, `typescript-strict`, `go-standard`, `rust-cargo`).
   - Keep frontmatter triggers/keys and `MANAGED_MARKER` canonical English.

2. **Catalog & Renderer (`src/spechatch/agents.py`):**
   - Add `CatalogEntry` dataclass (`name`, `kind`, `tier`, `summary`), `SKILL_CATALOG`, and `RULE_PACK_CATALOG`.
   - Derive `AVAILABLE_SKILLS` and `AVAILABLE_RULE_PACKS` from the catalogs.
   - Update `render_skill(skill, config, locale=None)` and `render_rule_pack(pack, config, locale=None)` to resolve `locale or config.locale` and render all 7 skills and 13 rule packs cleanly.
   - Add `add_agent_packs(config_path, names, *, kind_filter)` and `remove_agent_packs(config_path, names, *, kind_filter)` helpers that cleanly update `agents.skills` / `agents.rule_packs` in `spechatch.project.yml`.

3. **Scanner Detection (`src/spechatch/scanner.py`):**
   - Add `recommended_rule_packs(scan: ScanResult) -> list[str]` mapping detected languages/tooling (`python` + `uv` → `python-uv`, `typescript` → `typescript-strict`, `go` → `go-standard`, `rust` → `rust-cargo`).
   - Wire `auto_packs: bool = False` and `extra_packs: list[str] | None = None` into `build_config_from_scan()`.

4. **CLI & Docs (`src/spechatch/cli.py`, `src/spechatch/manpage.py`, `README.md`):**
   - Extend `_add_list_sync_subparsers` with `catalog [--tier]`, `add <names...> [--sync]`, and `remove <names...>`.
   - Add `--auto-packs` and `--packs` to `spechatch init`.
   - Update `COMMAND_DOCS` and `README.md`.

5. **Tests (`tests/test_agent_catalog.py`):**
   - Test catalog metadata, all 13 new packs across all 5 locales, `add`/`remove`/`--sync`, `init --scan` vs `--auto-packs` vs `--packs`, and multi-target sync.
