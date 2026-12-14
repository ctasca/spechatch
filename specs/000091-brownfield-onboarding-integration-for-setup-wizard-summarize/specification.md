---
id: 000091
kind: spec
title: Brownfield Onboarding Integration for Setup Wizard, Summarize, and Docs
status: done
epic_id: E-0006
depends_on:
  - "000090"
version: 0.83.0
created: 2026-12-14 16:15
updated: 2026-12-14 16:16
tests:
  required: true
  paths:
    - tests/test_setup_wizard.py
    - tests/test_setup_summarize.py
    - tests/test_agents_sync.py
---

# 000091 — Brownfield Onboarding Integration for Setup Wizard, Summarize, and Docs

## 1. Intent & Problem

Specs `000089` and `000090` delivered `spechatch hatch` for deterministic brownfield surface discovery and draft spec scaffolding. However, a developer onboarding an existing codebase via `spechatch setup wizard`, `spechatch setup summarize`, `docs/getting-started.md`, or the bundled `spechatch-driven-development` skill is not yet guided toward `spechatch hatch` when their repo has existing source code and `0` specs.

This final child spec of `E-0006` wires brownfield discovery and optional starter-spec hatching cleanly into the setup wizard, onboarding summary, bundled SDD skill, and Getting Started guide — completing `E-0006`.

## 2. Scope & Non-Goals

### In Scope
1. **Setup Wizard brownfield prompt (`src/spechatch/wizard.py`)**:
   - Add `brownfield_candidates_found: int = 0` and `hatched_specs_count: int = 0` to `WizardResult`.
   - When `specs` count is `0` and `discover_brownfield_surfaces(resolved_cwd)` finds `>= 1` candidates:
     - Prompt (default `False` so `--yes` remains fast and non-destructive): offer to hatch starter `draft` specs from discovered brownfield modules (`hatch_candidates`, capping default batch to top 5).
     - When declined (or `--yes`), surface a clear next-step tip (`spechatch hatch --dry-run` / `spechatch hatch -i`).
2. **Setup Summarize brownfield hint (`src/spechatch/setup_summary.py`)**:
   - Add `brownfield_candidates_count: int = 0` to `SetupSummary` (computed only when `initialized` is `True` and `specs_total == 0` to keep established repos fast).
   - Render a concise brownfield tip in `text` and `markdown` outputs when `specs_total == 0` and `brownfield_candidates_count > 0`.
3. **Bundled `spechatch-driven-development` skill (`src/spechatch/agents.py` + local `.agents/` sync)**:
   - Reference `spechatch hatch --dry-run` / `spechatch hatch -i` in Phase 1 (`Specify`) for bootstrapping brownfield codebases.
4. **Documentation (`docs/getting-started.md`)**:
   - Add a concise **"Brownfield Onboarding (`spechatch hatch`)"** section covering `--dry-run`, `--write`, `-i`, and `spechatch clarify`.
5. **Complete Epic `E-0006`**:
   - Verify all 5 Integration Acceptance Criteria (`IAC-1`–`IAC-5`) in `E-0006/EPIC.md` and mark `E-0006` `done` alongside `000091`.

### Out of Scope
- Adding a new MCP tool for `hatch` (CLI + `spechatch-driven-development` skill cover interactive/agent brownfield onboarding cleanly without expanding the 19-tool MCP surface).
- Changing `spechatch hatch` core discovery or scaffolding contracts from `000089`/`000090`.

## 3. Acceptance Criteria (GIVEN / WHEN / THEN)

- [x] **AC-1:** **GIVEN** a brownfield repository with existing source files and `0` specs, **WHEN** `spechatch setup wizard` runs interactively and the user confirms hatching starter specs, **THEN** `WizardResult.hatched_specs_count >= 1`, starter `draft` specs are created on disk, and `specs/ROADMAP.md` is updated.
- [x] **AC-2:** **GIVEN** a brownfield repository with existing source files and `0` specs, **WHEN** `spechatch setup wizard --yes` runs, **THEN** no starter specs are auto-created by default (`hatched_specs_count == 0`), `brownfield_candidates_found >= 1`, and the summary surfaces the `spechatch hatch` tip.
- [x] **AC-3:** **GIVEN** an initialized repository with `0` specs and existing source files, **WHEN** `spechatch setup summarize` runs in `text`, `markdown`, and `json` formats, **THEN** `brownfield_candidates_count >= 1` in JSON and `spechatch hatch` is suggested in `text` and `markdown`.
- [x] **AC-4:** **GIVEN** `render_skill("spechatch-driven-development", config)` and `docs/getting-started.md`, **WHEN** inspected, **THEN** both document the brownfield `spechatch hatch` onboarding workflow.
- [x] **AC-5:** **GIVEN** all 3 child specs of `E-0006` (`000089`, `000090`, `000091`) are complete, **WHEN** `make check` and `spechatch verify` execute, **THEN** all linters, type checks, tests, and strict spec verifications pass with zero errors and `E-0006` reaches `done`.

## 4. Edge Cases, Empty States & Error Handling

- **Initialized repo with existing specs (`specs_total > 0`):** `setup summarize` skips brownfield discovery (`brownfield_candidates_count == 0`) and `setup wizard` does not prompt to hatch.
- **Empty greenfield repo (`0` source files, `0` specs):** `brownfield_candidates_found == 0` / `brownfield_candidates_count == 0`; neither wizard nor summarize shows the brownfield hatch prompt/tip.
- **`--dry-run` in `setup wizard`:** Even if the user confirms hatching, `dry_run=True` ensures zero spec files are written.

## 5. Clarifications / Open Questions

- None. Completes Epic `E-0006` (`3/3`).
