---
id: '000102'
kind: spec
title: Deterministic Docs Q&A CLI (spechatch ask) and Core Guide Skill (spechatch-ask)
status: done
created: 2026-12-17 11:12
updated: 2026-12-17 11:29
tests:
  required: true
  links:
    - tests/test_ask.py
    - tests/test_agent_catalog.py
    - tests/test_completion.py
    - tests/test_readme_docs.py
---

# 000102 — Deterministic Docs Q&A CLI (`spechatch ask`) and Core Guide Skill (`spechatch-ask`)

## 1. Intent & Problem

Developers and AI coding agents frequently need quick, accurate answers about `spechatch` commands, configuration keys, workflows, and Incubator architecture without leaving the terminal or hallucinating stale CLI flags.

`https://spechatch.dev` now publishes deterministic, locale-aware static guide indexes (`/guides/index.json`, `/it/guides/index.json`, `/es/guides/index.json`, `/fr/guides/index.json`) and `/llms.txt` files. Adding a zero-LLM-key, deterministic `spechatch ask` CLI command paired with an optional `spechatch-ask` methodology skill gives:
1. **Humans in the terminal:** Instant, ranked, grounded excerpts and direct `https://spechatch.dev/.../#anchor` section links in their chosen `--locale` (default `en-US`), with local caching and offline fallback to the built-in `spechatch man` reference.
2. **AI coding agents:** Structured `--json` retrieval via `spechatch ask "<question>" --locale <locale> --json` so the user's IDE agent synthesizes a tailored, zero-hallucination answer grounded in live official guides.

## 2. Scope & Non-Goals

### In Scope
- **New module `src/spechatch/ask.py`:**
  - Typed Pydantic models (`AskMatch`, `AskResult`, `GuidesIndexPayload`, `GuideEntry`, `GuideSection`).
  - Locale resolution (`--locale` default `en-US`, supporting full BCP 47 codes `en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE` and short codes `en`, `it`, `es`, `fr`, `de`): maps `en`/`it`/`es`/`fr` to their respective `https://spechatch.dev[/<lang>]/guides/index.json` endpoint and falls back cleanly to `en` with `locale_fallback=True` for unsupported site locales (e.g. `de-DE`).
  - Local disk cache in `~/.cache/spechatch/guides-index-<lang>.json` (TTL `6` hours) with conditional `ETag` / `If-None-Match` validation and `--no-cache` bypass.
  - Graceful offline fallback (`--offline` or network failure): uses cached index if available, otherwise indexes the built-in `spechatch man --markdown` sections (`source="offline-manpage"`).
  - Pure-Python deterministic BM25 / weighted token-and-phrase ranker over `guide.title`, `section.heading`, and `section.content` with excerpt extraction centered on matched terms.
- **New CLI command `spechatch ask` (`src/spechatch/cli.py`):**
  - `spechatch ask <question...> [--locale LOCALE] [--limit N] [--json] [--offline] [--no-cache]`
  - Default `--locale en-US` (falls back to global `--lang` if `--locale` is omitted and `--lang` was explicitly passed, otherwise `en-US`).
  - Human-readable formatted terminal output showing matched section headings, concise grounded excerpts, clickable URLs, and source/locale metadata; `--json` outputs `AskResult` JSON.
- **Core Skill `spechatch-ask`:**
  - Registered in `SKILL_CATALOG` (`src/spechatch/agents.py`) as `kind="skill"`, `tier="core"`, added to `AgentsConfig.skills` defaults (`6 → 7` core skills; `17` total skills / `36` total packs), un-ignored in `.gitignore`, and synced to `.agents/skills/spechatch-ask/SKILL.md`.
  - Localized `"skill.spechatch-ask.body"` across all 5 locales (`en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`) using verified `spechatch ask` flags (`--locale`, `--limit`, `--json`, `--offline`).
- **Manpage, Docs & Shell Completion:**
  - Document `ask` in `src/spechatch/manpage.py`, `docs/cli-reference.md`, and `README.md`.
  - Add `ask` and its flags (`--locale`, `--limit`, `--json`, `--offline`, `--no-cache`) to `src/spechatch/completion.py`.
- **Tests:** `tests/test_ask.py` (unit + CLI tests with mocked HTTP, caching, ETag, locale routing, fallback, offline manpage, JSON output, no-match empty state), plus updates to `tests/test_agent_catalog.py` and `tests/test_completion.py`.

### Out of Scope
- Calling any external LLM API or requiring LLM API keys inside the `spechatch` CLI.
- Adding a new MCP tool (keeping the consolidated 11-tool MCP surface untouched; agents invoke `spechatch ask --json` via the core `spechatch-ask` skill).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a user runs `spechatch ask "how do I configure sandbox"` without `--locale`, **WHEN** the command executes against the guides index, **THEN** it defaults to `en-US` (`https://spechatch.dev/guides/index.json`), ranks relevant sections deterministically, and prints grounded excerpts with canonical `https://spechatch.dev/guides/...#anchor` URLs (exit `0`).
- [x] **AC-2:** **GIVEN** a user passes `--locale it-IT` (or `it`, `es-ES`, `fr-FR`), **WHEN** `spechatch ask "<query>" --locale <locale>` executes, **THEN** it queries the corresponding localized index (`https://spechatch.dev/<lang>/guides/index.json`) and returns answers/URLs in that locale; and **WHEN** an unsupported site locale (e.g. `de-DE`) is requested, **THEN** it falls back to `en` and sets `locale_fallback: true` (and notes the fallback in text output).
- [x] **AC-3:** **GIVEN** `--json` is passed to `spechatch ask`, **WHEN** the command finishes, **THEN** stdout contains valid JSON with `query`, `requested_locale`, `resolved_locale`, `locale_fallback`, `source`, `index_url`, and `results[]` (`rank`, `score`, `guide_slug`, `guide_title`, `heading`, `url`, `excerpt`).
- [x] **AC-4:** **GIVEN** `--offline` is passed or `spechatch.dev` is unreachable with no local cache, **WHEN** `spechatch ask "<query>"` executes, **THEN** it falls back cleanly to searching the built-in `spechatch man` sections (`source="offline-manpage"`) and returns exit `0` without crashing.
- [x] **AC-5:** **GIVEN** a fetched index is cached locally in the cache directory, **WHEN** a subsequent `spechatch ask` runs within the cache TTL, **THEN** it serves from cache (`source="cache"`) without network I/O; and **WHEN** `--no-cache` is passed, **THEN** it bypasses the fresh cache and fetches from remote.
- [x] **AC-6:** **GIVEN** `SKILL_CATALOG`, `AgentsConfig().skills`, and all 5 locale files (`en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`), **WHEN** `spechatch-ask` is inspected and rendered, **THEN** it is registered with `kind="skill"`, `tier="core"`, included in `AgentsConfig().skills` by default, renders cleanly in all 5 locales with verified `spechatch ask --locale ... --json` commands, and syncs to `.agents/skills/spechatch-ask/SKILL.md` via `spechatch agents sync`.
- [x] **AC-7:** **GIVEN** the updated CLI, manpage, README, completion scripts, and tests, **WHEN** `make lint`, `make typecheck`, and `make test` run, **THEN** all checks pass with `0` failures and zero documentation or locale parity drift.

## 4. Edge Cases, Empty States & Error Handling

- **Zero matching sections:** Print a clear, friendly message suggesting broader keywords or `spechatch man` (exit `0`), and return `"results": []` in `--json` mode.
- **Blank/whitespace-only query:** Exit `2` / `1` with a clear validation message rather than returning arbitrary sections.
- **Invalid `--limit` (`<= 0` or `> 20`):** Clamp or reject cleanly with a clear error message.
- **Corrupted cache file:** Ignore invalid JSON in cache, log no stack trace, and refetch cleanly from remote (or fall back to offline manpage).
- **Network timeout / HTTP 5xx:** Fall back to stale cache if available, else built-in `spechatch man` sections, never crashing with an unhandled exception.
- **Offline test isolation:** All tests in `tests/test_ask.py` use `tmp_path` for cache and mock HTTP transport — zero live network calls during `make test`.

## 5. Clarifications / Open Questions

- None. All `https://spechatch.dev[/<lang>]/guides/index.json` endpoints (`en`, `it`, `es`, `fr`) are live and verified (`200 OK`, `application/json`, `schema_version: 1`).
