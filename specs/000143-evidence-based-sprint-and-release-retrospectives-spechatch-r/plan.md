# 000143 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/retro.py`** (new offline-first module):
  - Pydantic models: `RetroSpecItem`, `RetroFrictionItem`, `RetroMemorySummary`, `RetroDeliveryMetrics`, `RetroReport`.
  - `build_retro_report(config, cwd, *, date_from=None, date_to=None, epic_id=None)`:
    - Uses `discover_specs()`, `collect_decisions()`, `collect_lessons()`, `load_run_ledger()`, and `compute_stale_specs()`.
    - Detects post-merge revisions by checking `## Change Delta` (or localized change delta heading) in spec body.
    - Computes delivery metrics, defect ratio, friction hotspots, memory summary (`defects_without_lessons`), and deterministic `action_items`.
  - `render_retro_markdown(report)` and `render_retro_text(report)`.
- **`src/spechatch/cli.py`**:
  - Register `retro` subcommand with `--since`, `--from`, `--to`, `--epic`, `--format` (`markdown|json|text`), `-o`/`--output`, `--config`.
  - Implement `_cmd_retro()`.
- **`src/spechatch/agents.py` & `src/spechatch/locales/*.json`**:
  - Add `CatalogEntry(name="spechatch-retro", kind="skill", tier="core", ...)` to `SKILL_CATALOG` and localized core skills tuple in `render_skill()`.
  - Add `skill.spechatch-retro.body` across all 5 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
- **`spechatch.project.yml` & `.gitignore`**:
  - Add `spechatch-retro` to `agents.skills`, unignore `!.agents/skills/spechatch-retro/`, and sync `.agents/skills/spechatch-retro/SKILL.md`.

## 2. Data Contracts & Dependencies

- Zero new external dependencies, env vars, DB tables, or MCP tools.
- Reuses `parse_since_window()` and ISO date parsing from `src/spechatch/roadmap_summary.py`.

## 3. Test Strategy

- **`tests/test_retro.py`**:
  - Test `build_retro_report()` & `spechatch retro` across `--format json|markdown|text`, `-o`, `--since`, `--from`/`--to`, `--epic`, repair-loop friction hotspots, post-merge `Change Delta` detection, `defects_without_lessons` + action items, empty window, and invalid flag combinations.
- **`tests/test_agent_catalog.py`**:
  - Update `SKILL_CATALOG` count (`27` → `28`) and total catalog count (`46` → `47`), assert `"spechatch-retro" in AVAILABLE_SKILLS`, and verify 5-locale rendering + `agents sync`.
- Run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
