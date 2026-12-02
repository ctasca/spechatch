# Plan — 000032: Native VS Code and GitHub Copilot Agent Sync Target

## Architecture

1. **`src/spechatch/agents.py`**:
   - Add `"copilot"` to `AVAILABLE_TARGETS`.
   - Add `_render_copilot_instruction_file(raw_rule_md: str) -> str` emitting `---\napplyTo: "**"\n---\n<!-- managed-by: spechatch -->\n\n<body>\n`.
   - Extend `sync_skills()` and `list_skills()` with `cwd / ".github" / "skills"` when `"copilot"` is in `config.agents.targets`.
   - Extend `sync_rules()` and `list_rules()` with `.github/copilot-instructions.md` and `.github/instructions/<stem>.instructions.md` mirroring + managed pruning when `"copilot"` is in `config.agents.targets`.
2. **`README.md`**:
   - Document `copilot` target and `.vscode/mcp.json` configuration.
3. **`tests/test_copilot_target.py`**:
   - Test skills, `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md` mirroring & pruning, unmanaged file preservation, `list_skills`/`list_rules` status, and Tier 3 custom packs.
