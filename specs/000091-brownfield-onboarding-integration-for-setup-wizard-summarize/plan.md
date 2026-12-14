# 000091 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/wizard.py`**:
   - Add `brownfield_candidates_found: int = 0` and `hatched_specs_count: int = 0` to `WizardResult`.
   - Near the end of `run_setup_wizard()` (after `sync_roadmap` and before final `doctor` check), check existing specs via `discover_specs(config, resolved_cwd)`:
     - If `len(existing_specs) == 0`: call `discover_brownfield_surfaces(resolved_cwd, project_name=config.project)`.
     - If candidates found: record `brownfield_candidates_found = len(candidates)`, prompt `prompter.confirm(f"Found {len(candidates)} brownfield module(s). Hatch starter draft specs for top {min(len(candidates), 5)} now?", default=False)`.
     - If confirmed: call `hatch_candidates(config, resolved_cwd, candidates[:5], dry_run=dry_run)` and record `hatched_specs_count = run_res.created_count`.
     - If declined: add a step/hint noting `spechatch hatch --dry-run` / `spechatch hatch -i`.

2. **`src/spechatch/setup_summary.py`**:
   - Add `brownfield_candidates_count: int = 0` to `SetupSummary`.
   - When `len(specs) == 0`: compute `len(discover_brownfield_surfaces(resolved_cwd, project_name=config.project).candidates)`.
   - In `render_setup_summary_text()` and `render_setup_summary_markdown()`, display a concise `spechatch hatch` hint when `summary.specs_total == 0 and summary.brownfield_candidates_count > 0`.

3. **`src/spechatch/agents.py` & `docs/getting-started.md`**:
   - Update `_render_skill_sdd()` Phase 1 to mention `spechatch hatch --dry-run` / `spechatch hatch -i` for brownfield repos, then run `uv run spechatch skills sync`.
   - Add a **Brownfield Onboarding (`spechatch hatch`)** section to `docs/getting-started.md`.

## 2. Data Contracts & Dependencies

- Backward-compatible optional fields (`brownfield_candidates_found: int = 0`, `hatched_specs_count: int = 0`, `brownfield_candidates_count: int = 0`).
- Zero new external dependencies.

## 3. Test Strategy

- **`tests/test_setup_wizard.py`**: Test brownfield repo with `--yes` (default no-write + `brownfield_candidates_found >= 1` + tip) and interactive confirm (`hatched_specs_count >= 1`, draft specs created).
- **`tests/test_setup_summarize.py`**: Test initialized brownfield repo with `0` specs (`brownfield_candidates_count >= 1` in JSON, `spechatch hatch` tip in text & markdown).
- **`tests/test_agents_sync.py`**: Assert `spechatch hatch` appears in rendered `spechatch-driven-development` skill.
