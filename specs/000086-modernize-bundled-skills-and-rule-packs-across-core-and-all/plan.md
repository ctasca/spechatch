# 000086 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/agents.py`**:
   - `_render_skill_sync_cursor(config)`:
     - Replace `uv run spechatch rules sync` with `spechatch rules sync`.
     - When `config.agents.compiler.enabled` is `True`, add a prominent **Universal Agent Compiler Mode** section instructing agents to edit `{config.agents.compiler.source_dir}/rules/` and run `spechatch agents compile` rather than editing `.agents/rules/` directly.
   - `_render_rule_release(config)`:
     - Mention preferring `spechatch_version(action="bump")` MCP tool when available alongside `{bump_cmd}`.
     - Generalize manifest staging wording to cover Python, Node/TS, Rust, and README badges (`pyproject.toml`, `package.json`, `Cargo.toml`, lockfiles, `README.md`).
   - `_render_rule_spec_first(config)`:
     - Normalize `subdir` when `subdir in (".", "")` so `spec` renders `` `{specs_dir}/` `` instead of `` `{specs_dir}/.` ``.
     - Add a bullet referencing active Architectural Decisions (`{config.resolved_decisions_dir()}` / `spechatch decisions list`) alongside `{config.paths.constitution_file}`.

2. **`src/spechatch/locales/{en-US,de-DE,es-ES,fr-FR,it-IT}.json`**:
   - Update 5 keys in all 5 locale files while preserving exact placeholders (`{{project}}`, `{{bump_cmd}}`, `{{check_cmd}}`) and idiomatic translations:
     - `skill.spechatch-architecture-design.body`
     - `skill.spechatch-security-review.body`
     - `skill.spechatch-code-review.body`
     - `skill.spechatch-bug-triage.body`
     - `skill.spechatch-semver.body`

3. **Local Repository Sync**:
   - Run `uv run spechatch skills sync` and `uv run spechatch rules sync` so `.agents/skills/spechatch-sync-cursor/SKILL.md` and `.agents/rules/spechatch-spec-first.md` (and any Cursor mirrors) reflect the updated templates.

## 2. Data Contracts & Dependencies

- No schema changes to `spechatch.project.yml`, MCP tool signatures, or CLI flags.
- No new external dependencies.
- Full compatibility with `<!-- managed-by: spechatch -->` non-destructive sync and `--dry-run`.

## 3. Test Strategy

- **`tests/test_agents_sync.py`**:
  - Verify `spechatch-sync-cursor` omits `uv run`, uses `spechatch rules sync`, and includes `spechatch agents compile` + `source_dir` when `compiler.enabled=True`.
  - Verify `release` rule uses language-agnostic manifest wording and mentions `spechatch_version`.
  - Verify `spechatch-spec-first` renders `specs/` (not `specs/.`) and references `decisions`.
- **`tests/test_agent_catalog.py` & `tests/test_i18n.py`**:
  - Verify all 5 upgraded methodology skills across all 5 locales contain the expected SpecHatch CLI/MCP references (`spechatch decisions add`, `spechatch security audit`, `spechatch security scan`, `spechatch verify`, `spechatch new bugfix`, `spechatch_version`) and pass full placeholder/key parity checks.
