# 000129 — Technical Plan

## 1. Architecture & Modules

1. **Locale Catalogs (`src/spechatch/locales/{en-US,de-DE,es-ES,fr-FR,it-IT}.json`):**
   - Fix CLI/MCP flags in `skill.spechatch-release.body`, `skill.spechatch-review.body`, `skill.spechatch-security.body`, and `skill.spechatch-triage.body`.
   - Add `spechatch board` / `board --local`, `spechatch incubator init`, `spechatch_doctor`, `spechatch_epic`, and `spechatch config show/validate/set` to `skill.spechatch-onboard.body` and `skill.spechatch-security.body`.
   - Switch `spec.specification.body`, `epic.body`, `bugfix.body`, `hotfix.body`, `code_review.body`, and `generic.body` from EARS to BDD (`GIVEN / WHEN / THEN`) with `**AC-1:**` (fixing `fr-FR` `**AC-1:**` spacing).
   - Refresh `blueprint.body`, `constitution.header`, and `constitution.governance` with modern SDD/TDLE workflows.
   - Add 3 new localized decision fallback keys (`decision.none_bullet`, `decision.scope_all`, `decision.specs_none`) across all 5 locales.
2. **Clarify & Template Rendering (`src/spechatch/clarify.py`, `src/spechatch/templates.py`, `src/spechatch/constitution.py`):**
   - `clarify.py`: Match `**(?:I)?AC-` in `_AC_LINE_RE`; expand `_OUT_OF_SCOPE_RE` with localized patterns for `de-DE`, `es-ES`, `fr-FR`, `it-IT`; limit `missing_out_of_scope` warning to `spec` and `epic` kinds (so terse `bugfix`/`hotfix`/`code-review` templates don't false-warn).
   - `templates.py`: Replace hardcoded English fallbacks in `render_decision_document()` with `t("decision.none_bullet", ...)`, `t("decision.scope_all", ...)`, `t("decision.specs_none", ...)`.
   - `constitution.py`: Render active `sandbox` (when `config.sandbox.enabled`) and `security.scanners` (when configured) guardrails in generated `constitution.md`.
3. **Bundled Agents & Marketplace (`src/spechatch/agents.py`, `src/spechatch/agents_market.py`):**
   - `agents.py`: Fix `spechatch-security` catalog summary; add `--lint-tests`, `verify.lint_tests`, `verify.strict_scope`, `spechatch_verify(mode="verify")`, `spechatch_doctor`, `spechatch_epic`, and `spechatch board` to `_render_skill_sdd` and `_render_skill_context`.
   - `agents_market.py`: Reuse `_PROMPT_INJECTION_PATTERNS` from `agent_compiler.py` inside `scan_skill_files()`, and route `sync=True` through `compile_and_sync_agents` when `config.agents.compiler.enabled` is `True`.
4. **CI Scaffolding (`src/spechatch/ci_init.py`):**
   - Pin `actions/checkout`, `astral-sh/setup-uv`, and `actions/github-script` to verified 40-char commit SHAs.
   - Pass `github.base_ref` via `env: BASE_REF: ${{ github.base_ref }}` in `run:`.
   - Add `concurrency:` block, wire `lint_tests` into `build_ci_summary` / `verify_repository`, match `(?:I)?AC-` in `_AC_CHECKBOX_RE`, and resolve terminal/closed statuses from `config.statuses.definitions`.
5. **Repo Sync:** Re-run `spechatch agents sync` (and Cursor rule mirror if needed) so `.agents/skills/` and `.agents/rules/` reflect the updated bundled skills.

## 2. Data Contracts & Dependencies

- Zero new runtime or dev dependencies.
- MCP tool surface unchanged (`11 full / 5 core`).
- 3 new i18n keys (`decision.none_bullet`, `decision.scope_all`, `decision.specs_none`) added identically across all 5 locale JSONs.

## 3. Test Strategy

- `tests/test_clarify.py`: Verify BDD templates pass `clarify` cleanly, `**IAC-` backward compat, and multilingual `Out of Scope` recognition across all 5 locales.
- `tests/test_ci_init_and_summary.py`: Verify 40-char SHA pins, `env:` base-ref hygiene, `concurrency:`, `lint_tests`, and custom closed status category handling.
- `tests/test_agent_catalog.py` & `tests/test_agents_sync.py`: Verify corrected CLI/MCP flags and coverage of `board`, `incubator init`, `spechatch_doctor`, `spechatch_epic`, `--lint-tests`.
- `tests/test_agents_market.py`: Verify prompt-injection detection in `scan_skill_files()` and compiler-mode sync delegation.
- `tests/test_create_blueprint.py`, `tests/test_cli_init_constitute.py`, `tests/test_i18n.py`: Verify modernized blueprint/constitution output, localized decision fallbacks, and 100% 5-locale key/placeholder parity.
