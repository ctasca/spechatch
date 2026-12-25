# 000138 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/agents.py`**:
  - Add `CatalogEntry(name="spechatch-checkpoint", kind="skill", tier="core", summary=...)` to `SKILL_CATALOG` alongside `spechatch-context` and `spechatch-driven-development`.
  - Add `"spechatch-checkpoint"` to the localized core skills tuple in `render_skill()`.
  - Extend the `t(f"skill.{name}.body", ...)` interpolation kwargs in `render_skill()` with `constitution_file=config.paths.constitution_file`, `specs_dir=config.paths.specs_dir`, `decisions_dir=config.resolved_decisions_dir()`, and `roadmap_file=config.paths.roadmap_file`.
- **`src/spechatch/config.py`**:
  - Add `"spechatch-checkpoint"` to `AgentsConfig.skills` default factory list.
- **`src/spechatch/locales/{en-US,es-ES,it-IT,fr-FR,de-DE}.json`**:
  - Add `"skill.spechatch-checkpoint.body"` localized in each of the 5 supported languages, bundling context gathering, SDD workflow alignment, MCP + Incubator health verification (`spechatch_doctor` / `spechatch doctor`), and Git branch readiness into one checklist.
- **`spechatch.project.yml` & `.agents/skills/spechatch-checkpoint/SKILL.md`**:
  - Add `spechatch-checkpoint` under `agents.skills` and run `uv run spechatch agents sync` to materialize `.agents/skills/spechatch-checkpoint/SKILL.md`.
- **`docs/ai-agents-and-mcp.md`**:
  - Add `spechatch-checkpoint` to the Core skills list and update the total bundled pack count.

## 2. Data Contracts & Dependencies

- No new external dependencies, CLI subcommands, environment variables, or MCP tools.
- `AgentsConfig.skills` default list adds `"spechatch-checkpoint"` (strictly backward-compatible; existing `spechatch.project.yml` files continue to load unchanged).
- `SKILL.md` frontmatter preserves `name` and JSON-quoted `description`, followed by `<!-- managed-by: spechatch -->`.

## 3. Test Strategy

- **`tests/test_agent_catalog.py`**:
  - Update catalog count assertions (`len(SKILL_CATALOG) == 27`, `len(list_catalog(kind_filter="all")) == 46`).
  - Assert `"spechatch-checkpoint" in AVAILABLE_SKILLS`.
  - Add `test_core_checkpoint_skill_all_locales_and_sync` covering AC-1, AC-2, and AC-3 (catalog entry tier, `AgentsConfig().skills` default, all 5 locales rendering required tokens and custom paths, valid YAML frontmatter, and end-to-end `init` + `agents sync` + `agents sync --dry-run`).
- Run `make lint`, `make typecheck`, and `spechatch_test_run` (or `make test`) to verify AC-4 with zero regressions.
