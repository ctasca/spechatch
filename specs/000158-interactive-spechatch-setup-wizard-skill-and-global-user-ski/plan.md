# 000158 — Technical Plan

## 1. Architecture & Modules

### `src/spechatch/agents.py`
- Add `CatalogEntry(name="spechatch-setup-wizard", kind="skill", tier="core", summary=...)` to `SKILL_CATALOG`.
- Include `"spechatch-setup-wizard"` in `render_skill(...)`'s localized core skills tuple.
- Add `GLOBAL_SKILL_TARGETS: dict[str, tuple[str, ...]]` mapping IDE names to home-relative skill root paths:
  - `"antigravity"`: `(".gemini", "config", "skills")`
  - `"claude"`: `(".claude", "skills")`
  - `"cursor"`: `(".cursor", "skills")`
  - `"codex"`: `(".codex", "skills")`
- Add `resolve_global_skill_roots(targets=("auto",), *, home_dir=None, target_dir=None) -> list[Path]`:
  - If `target_dir` is provided, return `[target_dir]`.
  - Parse target list (`"auto"`, `"all"`, or explicit IDE names); raise `AgentSyncError` on unknown targets.
  - For `"auto"`, check parent IDE config dirs (`~/.gemini/config`, `~/.claude`, `~/.cursor`, `~/.codex`) and return matching `skills/` roots (defaulting to `~/.gemini/config/skills` if none exist yet).
- Add `install_global_skills(names, *, targets=("auto",), home_dir=None, target_dir=None, locale="en-US", force=False, dry_run=False) -> SyncReport`:
  - Validates every requested name is a bundled skill in `AVAILABLE_SKILLS` (raising `AgentSyncError` otherwise).
  - Renders each skill using `default_project_config(project="your-project", locale=locale)` so it works without any `spechatch.project.yml`.
  - For each target root, writes `<root>/<skill_name>/SKILL.md` with UTF-8 LF newlines, reusing the same `MANAGED_MARKER` safety logic (`created` / `updated` / `unchanged` / `skipped_unmanaged`).

### `src/spechatch/locales/*.json`
- Add `"skill.spechatch-setup-wizard.body"` to `en-US.json`, `it-IT.json`, `es-ES.json`, `fr-FR.json`, and `de-DE.json`.

### `src/spechatch/cli/_common.py` & `src/spechatch/cli/agents.py`
- In `_add_list_sync_subparsers` (`_common.py`): add `--global` (`dest="install_global"`), `--ide` (default `"auto"`), `--target-dir`, `--force`, and `--dry-run` options to the `add` subparser.
- In `_cmd_agent_group` (`agents.py`): handle `action == "add"` with `getattr(args, "install_global", False)` **before** loading `spechatch.project.yml` so `--global` works in any directory without an existing project config. Reject `group == "rules"` cleanly with exit code `1`.

### Docs
- Regenerate `docs/cli-reference.md` via `uv run spechatch man --markdown -o docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- Zero new runtime dependencies; zero MCP tool additions.
- CLI contract:
  - `spechatch skills add <name>... --global [--ide auto|all|antigravity,claude,cursor,codex] [--target-dir PATH] [--force] [--dry-run]`
  - `spechatch agents add <name>... --global [...]` (equivalent for skills).

## 3. Test Strategy

- **`tests/test_setup_wizard_skill.py`** (new):
  - `AC-1`: Render `spechatch-setup-wizard` across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), asserting valid frontmatter, `MANAGED_MARKER`, and setup workflow steps.
  - `AC-2`: Run `run_cli(["skills", "add", "spechatch-setup-wizard", "--global", "--target-dir", ...])` in an empty directory with no `spechatch.project.yml`, verifying exit `0` and written `SKILL.md`.
  - `AC-3`: Test `resolve_global_skill_roots` / `install_global_skills` with `--ide auto` (detects existing IDE dirs; falls back to Antigravity when none exist), `--ide all` (all 4 IDEs), and `--dry-run`.
  - `AC-4`: Verify unmanaged `SKILL.md` is skipped without `--force` and overwritten with `--force`; managed files update in place and are idempotent (`unchanged`).
  - Edge cases: unknown skill name, invalid `--ide`, `rules add --global` rejection.
- **Repo verification (`AC-5`):** `make lint`, `make typecheck`, `spechatch_test_run` (including `tests/test_readme_docs.py`), and `spechatch_verify`.
