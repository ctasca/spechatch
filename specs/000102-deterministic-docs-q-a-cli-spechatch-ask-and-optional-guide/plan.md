# 000102 — Implementation Plan

## 1. Architecture & Modules

1. **`src/spechatch/ask.py` (New Module):**
   - **Locale Resolution (`resolve_site_locale(requested: str) -> tuple[str, bool, str]`):**
     - Supported site prefixes: `{"en": "", "it": "it", "es": "es", "fr": "fr"}`.
     - Extracts primary subtag (`requested.strip().lower().split("-")[0].split("_")[0]`).
     - If supported → `(lang, False, url)`; else → `("en", True, f"{base_url}/guides/index.json")`.
   - **Caching & Fetch (`load_guides_index(...)`):**
     - Cache path: `Path.home() / ".cache" / "spechatch" / f"guides-index-{lang}.json"` (overrideable via `cache_dir` parameter for isolated tests) plus sidecar metadata (`etag`, `fetched_at`).
     - Fresh cache hit (`age < 21600s` and not `no_cache`) → returns `(payload, "cache")`.
     - Remote fetch via `urllib.request.urlopen` (zero extra dependencies, respects `get_settings().timeout`), sending `If-None-Match` when stale cache has an ETag (`304 Not Modified` refreshes cache timestamp and returns cached payload).
     - On network error or `--offline`: uses stale cache if present (`source="cache"`), else builds an in-memory `GuidesIndexPayload` by parsing `render_full_man_markdown()` from `spechatch.manpage` (`source="offline-manpage"`).
   - **Deterministic Ranker (`search_guides_index(payload, query, limit=5)`):**
     - Tokenizes query & documents (lowercased alphanumeric + hyphenated flags like `--dry-run`, `--locale`).
     - Computes BM25-style IDF-weighted term scores with field weights (`heading`: `3.0x`, `guide_title`: `1.8x`, `content`: `1.0x`) plus exact phrase bonus (`+4.0` in heading, `+2.0` in content).
     - Builds concise, readable excerpts centered on the best matching line(s) (max `360` chars).
   - **Formatter (`format_ask_text(result: AskResult) -> str`):**
     - Renders clean terminal output with header (locale, source, fallback notice if any), numbered ranked answers (`title > heading`, URL, excerpt), or friendly empty-state message.
2. **`src/spechatch/cli.py`:**
   - Register `ask` subparser (`question` `nargs="+"`, `--locale`, `--limit`, `--json`, `--offline`, `--no-cache`).
   - Effective locale priority: explicit `--locale` → explicit global `--lang` → `"en-US"`.
   - Handler `_cmd_ask(args)` calls `ask_guides(...)` and prints JSON or formatted text.
3. **`src/spechatch/agents.py`, `src/spechatch/config.py`, `.gitignore`, & `src/spechatch/locales/{en-US,it-IT,de-DE,es-ES,fr-FR}.json`:**
   - Add `CatalogEntry(name="spechatch-ask", kind="skill", tier="core", ...)` to `SKILL_CATALOG` (17 skills, 36 total packs) and add `"spechatch-ask"` to `AgentsConfig.skills` defaults (`6 → 7` core skills).
   - Add `"skill.spechatch-ask.body"` to all 5 locale files with grounded instructions to run `spechatch ask "<question>" --locale <locale> --json` and cite returned `https://spechatch.dev/...` URLs.
   - Add `!.agents/skills/spechatch-ask/` to `.gitignore` and sync `.agents/skills/spechatch-ask/SKILL.md`.
4. **`src/spechatch/manpage.py`, `src/spechatch/completion.py`, `README.md`, `docs/cli-reference.md`:**
   - Document `ask` in `manpage.py`, regenerate `docs/cli-reference.md`, and add `ask` to `README.md` CLI table.
   - Add `ask` completion flags across all 4 shells in `src/spechatch/completion.py`.

## 2. Data Contracts & Dependencies

- **Pydantic v2 Models (`src/spechatch/ask.py`):**
  - `GuideSection(heading: str, level: int, anchor: str, url: str, content: str)`
  - `GuideEntry(slug: str, title: str, url: str, summary: str, sections: list[GuideSection])`
  - `GuidesIndexPayload(schema_version: int, locale: str, site: str, generated_at: str, locales: dict[str, str], guide_count: int, section_count: int, guides: list[GuideEntry])`
  - `AskMatch(rank: int, score: float, guide_slug: str, guide_title: str, heading: str, url: str, excerpt: str)`
  - `AskResult(query: str, requested_locale: str, resolved_locale: str, locale_fallback: bool, source: Literal["remote", "cache", "offline-manpage"], index_url: str, results: list[AskMatch])`
- **External Contract:** Consumes `https://spechatch.dev[/<lang>]/guides/index.json` (`schema_version: 1`).
- **Dependencies:** Zero new third-party dependencies (uses Python stdlib `urllib.request`, `json`, `math`, `re` + existing `pydantic`).

## 3. Test Strategy

- **`tests/test_ask.py` (AC-1..AC-5):**
  - Default `en-US` query ranking & URL formatting; `--locale it-IT` / `es-ES` / `fr-FR` routing; unsupported `de-DE` fallback (`locale_fallback=True`).
  - `--json` output schema validation (`AskResult`).
  - Cache hit (`source="cache"`), `ETag` `304 Not Modified` refresh, `--no-cache` bypass, corrupted cache recovery.
  - `--offline` and network-failure fallback to built-in `spechatch man` (`source="offline-manpage"`).
  - Zero-match empty state and blank-query error handling.
  - All tests use `tmp_path` cache and mocked HTTP transport (zero live network calls).
- **`tests/test_agent_catalog.py` (AC-6):**
  - Update catalog counts (`16 -> 17` skills, `35 -> 36` total) and add `test_optional_ask_skill_all_locales_and_add_sync`.
- **`tests/test_completion.py` & `tests/test_readme_docs.py` (AC-7):**
  - Verify `ask` flags in shell completions and zero README/CLI reference drift.
