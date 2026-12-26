# 000145 — Technical Plan

## 1. Architecture & Modules

- `src/spechatch/specs.py`: Add `FIBONACCI_DECK = (1, 2, 3, 5, 8, 13, 21)`, `estimate: int | None = None` on `SpecFrontmatter` and `SpecRecord`, and `task_points_total: int | None = None` parsed from `tasks.md`.
- `src/spechatch/estimate.py`: Offline-first estimation engine (`set_spec_estimate`, `estimate_from_tasks`, `clear_spec_estimate`, `build_calibration_anchors`, `nearest_fibonacci`).
- `src/spechatch/roadmap.py`: Conditional localized `Points` column + Epic child point roll-up.
- `src/spechatch/cli.py` & `src/spechatch/manpage.py`: Add `spechatch estimate` command and manpage documentation.
- `src/spechatch/agents.py` & `src/spechatch/locales/*.json`: Add 5-locale `spechatch-planning-poker` (`tier="methodology"`) skill and `roadmap.col.points` translations.
- `spechatch.project.yml` & `.gitignore`: Enable and whitelist `spechatch-planning-poker` (`LL-0002`).

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies; zero new MCP tools.
- Frontmatter contract: `estimate: 1 | 2 | 3 | 5 | 8 | 13 | 21` (optional integer).

## 3. Test Strategy

- `tests/test_estimate.py`: Unit and CLI tests covering `AC-1` through `AC-6` (Fibonacci validation, task roll-up, `>= 13` split warning, conditional `ROADMAP.md` `Points` column, calibration anchors, 5-locale skill rendering).
- `tests/test_agent_catalog.py`: Update skill catalog count and verify `spechatch-planning-poker` under `tier="methodology"`.
