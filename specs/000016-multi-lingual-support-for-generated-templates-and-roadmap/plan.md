# 000016 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/i18n.py`** (new module):
  - `SUPPORTED_LOCALES: tuple[str, ...] = ("en-US", "es-ES", "it-IT", "fr-FR", "de-DE")`
  - `LOCALE_ALIASES: dict[str, str] = {"en": "en-US", "es": "es-ES", "it": "it-IT", "fr": "fr-FR", "de": "de-DE"}`
  - `DEFAULT_LOCALE: str = "en-US"`
  - `LocaleError(ValueError)` for unsupported locale codes.
  - `normalize_locale(raw: str) -> str`: strips whitespace, replaces `_` with `-`, resolves 2-letter aliases (`en` → `en-US`, `it` → `it-IT`, etc.) or canonicalizes `ll-RR` casing (`it-it` → `it-IT`), validates membership in `SUPPORTED_LOCALES`, raises `LocaleError` otherwise.
  - `resolve_locale(*, cli_lang: str | None = None, env_locale: str | None = None, project_locale: str | None = None) -> str`: enforces `--lang` > `SPECHATCH_LOCALE` > `project_locale` > `"en-US"`.
  - `load_catalog(locale: str) -> dict[str, str]`: cached (`@lru_cache`) loader reading `spechatch.locales/<locale>.json` via `importlib.resources.files("spechatch.locales")`.
  - `t(key: str, locale: str = DEFAULT_LOCALE, **kwargs: object) -> str`: fetches localized string with `en-US` fallback, applying safe `{{placeholder}}` token replacement (preserving literal `{...}` braces in Markdown/code blocks).
- **`src/spechatch/locales/`** (new package with `__init__.py` + `en-US.json`, `es-ES.json`, `it-IT.json`, `fr-FR.json`, `de-DE.json`):
  - Flat dot-namespaced keys grouped by surface: `spec.*`, `plan.*`, `tasks.*`, `epic.*`, `bugfix.*`, `hotfix.*`, `brainstorm.*`, `nice_to_have.*`, `code_review.*`, `generic.*`, `constitution.*`, `blueprint.*`, `roadmap.*`.
  - `en-US.json` strings match current English output verbatim so existing projects and tests remain 100% byte-compatible.
- **`src/spechatch/config.py`**:
  - Add `locale: str = DEFAULT_LOCALE` to `ProjectConfig`, normalized & validated in `_validate_counters` (or field validator) via `normalize_locale`.
  - Accept optional `locale: str = DEFAULT_LOCALE` in `default_project_config(project: str, *, locale: str = DEFAULT_LOCALE)`.
- **`src/spechatch/settings.py`**:
  - Add `locale: str | None = None` to `SpechatchSettings` and `_OptionalSettingsFields`.
- **`src/spechatch/templates.py`**:
  - Add optional `locale: str | None = None` parameter to `render_spec_artifacts(...)` (defaulting to `config.locale`).
  - Route all built-in renderers (`_builtin_spec_specification`, `_builtin_spec_plan`, `_builtin_spec_tasks`, `_builtin_epic`, `_builtin_bugfix`, `_builtin_hotfix`, `_builtin_brainstorm`, `_builtin_nice_to_have`, `_builtin_code_review`, `_builtin_generic`) through `t(..., locale)`.
  - Preserve custom override precedence (`_load_override_template` runs first).
- **`src/spechatch/constitution.py`**:
  - Add optional `locale: str | None = None` parameter to `render_constitution_markdown(...)` (defaulting to `config.locale`).
  - Render all built-in headings, guardrails, labels, and notes via `t(..., locale)`.
- **`src/spechatch/blueprint.py`**:
  - Add optional `locale: str = DEFAULT_LOCALE` parameter to `create_blueprint(...)` and helper `render_builtin_blueprint(locale)`.
  - Preserve explicit `--template` and `.spechatch/templates/blueprint.md` override precedence.
- **`src/spechatch/roadmap.py`**:
  - Add optional `locale: str | None = None` parameter to `render_roadmap`, `diff_roadmap`, `sync_roadmap` (defaulting to `config.locale`).
  - Localize `# SPECS-ROADMAP` (keep or localize title? Keep `# SPECS-ROADMAP` or localize? Let's localize section headings, column headers, and `"done"` progress suffix while keeping `<!-- managed-by: spechatch -->` and canonical status badges `` `done` ``).
- **`src/spechatch/cli.py`**:
  - Add global `--lang` option to root parser (`spechatch --lang <locale> ...`).
  - Add `--lang` option to `spechatch init` (persists `locale` in `spechatch.project.yml` and renders constitution in that locale).
  - Resolve effective locale via `resolve_locale(cli_lang=args.lang, env_locale=settings.locale, project_locale=config.locale)` and pass it into `new`, `constitute`, `create blueprint`, `roadmap sync`, `roadmap diff`, and `verify` (for roadmap drift check).
- **Docs**:
  - Document `SPECHATCH_LOCALE` in `.env.example` and `README.md`, and document `--lang` / `locale` in `README.md`.

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies (uses Python stdlib `json`, `importlib.resources`, `functools.lru_cache`).
- `spechatch.project.yml`: optional top-level `locale: en-US | es-ES | it-IT | fr-FR | de-DE` (defaults to `en-US`; 2-letter shorthands like `it` normalize to `it-IT`).
- Environment variable: `SPECHATCH_LOCALE` (client/general setting in `SpechatchSettings`).
- CLI flag: `--lang <locale>` (global option and `init` option).

## 3. Test Strategy

- `tests/test_i18n.py`:
  - Key parity and `{{placeholder}}` parity across `en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE` JSON catalogs.
  - Normalization (`it_it` → `it-IT`, `it` → `it-IT`, `DE` → `de-DE`) and invalid locale rejection (`LocaleError`, `ConfigError`).
  - Fallback to `en-US` when a key is absent from a locale catalog.
  - Precedence resolution: `--lang` > `SPECHATCH_LOCALE` > `config.locale` > `"en-US"`.
  - End-to-end rendering tests for `render_spec_artifacts`, `render_constitution_markdown`, `create_blueprint`, and `render_roadmap` across all 5 locales, confirming canonical frontmatter keys/statuses remain English while headings/prose are localized.
  - Custom template override precedence over localized built-in templates.
  - CLI tests (`init --lang it-IT`, `--lang es-ES new`, `--lang fr-FR constitute`, `--lang de-DE create blueprint`, `--lang it-IT roadmap sync/diff`, invalid `--lang` error exit).
- `tests/test_readme_docs.py`:
  - Existing doc-drift tests verify `SPECHATCH_LOCALE` and CLI flags stay documented.
