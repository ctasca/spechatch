# 000107 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/constitution.py`:**
  - Add `"{{decisions_dir}}": config.paths.decisions_dir` to custom template `replacements`.
  - Pass `decisions_dir=config.paths.decisions_dir` into `t("constitution.governance", ...)`.
- **`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`:**
  - Update `constitution.governance` in all 5 locales to include a localized `Decisions Directory` line using `` `{{decisions_dir}}` ``.
  - Update `constitution.header` Section 1 in all 5 locales to concisely reference Architectural Decisions (`DEC-*`) and testable `GIVEN / WHEN / THEN` Acceptance Criteria.
- **`specs/constitution.md`:**
  - Replace the v0.2.0 starter template with SpecHatch's concise (~95–115 lines) v0.97.x Project Constitution covering all 6 sections aligned with `spechatch.project.yml`, `pyproject.toml`, and `.agents/rules/`.
- **`tests/test_constitution_sync.py`:**
  - Test `render_constitution_markdown` across all 5 locales (checking `decisions_dir`, `DEC-*`, `GIVEN / WHEN / THEN`, and zero leftover `{{...}}` tokens) plus custom template `{{decisions_dir}}` substitution.
  - Test that SpecHatch's own `specs/constitution.md` stays in sync with `spechatch.project.yml` (`mode`, paths, `decisions_dir`, test-required kinds, declared `make` targets, configured pytest runner command) and no longer carries the starter-template banner.

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero CLI or MCP schema changes.
- Custom constitution template placeholders gain additive `{{decisions_dir}}` (fully backward-compatible).

## 3. Test Strategy

- **`tests/test_constitution_sync.py`:** Covers AC-1, AC-2, and AC-3.
- **Existing suites (`tests/test_i18n.py`, `tests/test_cli_init_constitute.py`) + `spechatch_verify` + `make check`:** Covers AC-4 and guarantees locale parity and zero regressions.
