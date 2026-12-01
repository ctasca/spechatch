# Plan — 000031: Tier 3 Custom and Team-Owned Agent Packs

## Architecture

1. **`src/spechatch/config.py`**:
   - Add `pack_dirs: list[str] = Field(default_factory=lambda: [".spechatch/packs"])` to `AgentsConfig`.
2. **`src/spechatch/agents.py`**:
   - Extend `CatalogTier = Literal["core", "methodology", "tooling", "custom"]`.
   - Implement `_resolve_pack_dirs(config, cwd)`, `_substitute_pack_tokens(text, config)`, `_ensure_managed_marker(text)`, and `discover_custom_packs(config, cwd)`.
   - Thread `cwd: Path | None = None` into `render_skill()`, `render_rule_pack()`, `_desired_managed_rules()`, `list_catalog()`, `add_agent_packs()`, and `remove_agent_packs()` so custom packs are resolved transparently everywhere while remaining 100% backwards-compatible when `cwd` is omitted.
3. **`src/spechatch/cli.py` & `README.md`**:
   - Add `"custom"` to `--tier` choices on `catalog`, pass `config` & `cwd` to `list_catalog()`, `add_agent_packs()`, and `remove_agent_packs()`.
   - Document `agents.pack_dirs` and Tier 3 custom packs in `README.md`.
4. **`tests/test_custom_agent_packs.py`**:
   - Cover repo-local custom skills/rules (single & multi-file), external shared team `pack_dir`, built-in override precedence, token substitution, and full CLI `catalog`/`add --sync`/`list`/`remove` across all 4 targets.
