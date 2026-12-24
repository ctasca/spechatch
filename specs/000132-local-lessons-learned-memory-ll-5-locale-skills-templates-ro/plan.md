# 000132 — Technical Plan

## 1. Architecture & Modules

### 1.1 Core Lessons Module (`src/spechatch/lessons.py`) & Config (`src/spechatch/config.py`)
- **`config.py`:** Add optional `lessons_dir: str | None = None` to `PathsConfig` and `resolved_lessons_dir() -> str` helper on `ProjectConfig` defaulting to `f"{self.paths.specs_dir}/lessons"` (mirroring `resolved_decisions_dir()`).
- **`lessons.py`:** Mirror `src/spechatch/decisions.py` cleanly:
  - `LessonError`, `LessonStatus = Literal["active", "promoted", "retired"]`, `LessonSeverity = Literal["low", "medium", "high", "critical"]`.
  - `LessonRecord(BaseModel)` & `LessonEntry(BaseModel)` with strict field validators (including `re:<pattern>` regex validation on `error_signature`).
  - `collect_lessons(config, cwd, *, status="active", severity=None, tag=None, path_filter=None) -> tuple[list[LessonEntry], list[str]]`
  - `allocate_next_lesson_id(config, cwd) -> str` (`LL-0001` ...)
  - `create_lesson(...) -> tuple[LessonEntry, Path]`
  - `retire_lesson(lesson_id, config, cwd, *, reason=None) -> LessonEntry`
  - `promote_lesson(lesson_id, config, cwd, *, to: Literal["rule", "decision"], yes: bool = False) -> tuple[LessonEntry, Path]`
  - `match_lessons_for_files(lessons, touched_files, *, limit=5) -> list[LessonEntry]` (deterministic ranking: scope-matched first, then severity `critical > high > medium > low`, then recency/ID).
  - `find_dead_lesson_scopes(lessons, cwd) -> list[tuple[LessonEntry, str]]` (reusing repo file glob check for `active` lessons only).

### 1.2 CLI Integration (`src/spechatch/cli.py`)
- Add `lessons` subcommand group (`add`, `list`, `show`, `retire`, `promote`) with `--json` output on every subcommand and interactive confirmation prompt (bypassed with `--yes`) on `promote`.

### 1.3 Context, Search, Verify & Roadmap (`mcp_server.py`, `search.py`, `verify.py`, `roadmap.py`)
- **`mcp_server.py`:** Surface `active_lessons` (top-N, bounded to 5) in `spechatch_context` response and support `kind="lesson"` in `spechatch_context(query=...)` — **zero new MCP tools**, preserving 11 `full` / 5 `core` and schema character budgets.
- **`search.py`:** Add `_build_lesson_document()` and index `specs/lessons/LL-*.md` in `search_repository()` (supporting `kind="lesson"`).
- **`verify.py`:** Surface active scoped `LL-*` reminders for staged/diffed files and emit `dead_lesson_scope` warnings for active lessons with unmatched `scope:` globs.
- **`roadmap.py`:** Render a compact **Lessons Learned (`LL-*`)** table of active lessons in `specs/ROADMAP.md` (omitted when zero active lessons exist, mirroring `DEC-*`).

### 1.4 Local Live Spec Board (`board_local.py`, `incubator/static/board.js`, `board.css`, `routes_board.py`)
- **`board_local.py`:** Include `lessons_dir` in `compute_local_board_fingerprint()` and populate `lessons` list in `build_local_board_data()`.
- **`routes_board.py` & `board.js` / `board.css`:** Add `Lessons` button to the top navigation switcher (`Board | Graph | Decisions | Lessons`), render `LL-*` cards (ID, status pill, severity badge, title, `scope:` globs, `source_spec`, `tags`, prevention preview) with status/search filtering, and default `data.lessons || []` safely.

### 1.5 5-Locale Templates, Bundled Skills & Generators (`templates.py`, `agents_market.py`, `constitution.py`, `agent_compiler.py`)
- **`templates.py`:** Add `LessonTemplateContext` and `render_lesson_document()` localized across `en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`.
- **`agents_market.py`:** Add bundled `spechatch-lessons` skill (all 5 locales) and update `spechatch-context`, `spechatch-triage`, `spechatch-review`, and `spechatch-driven-development` (all 5 locales). Sync updated skills into `.agents/skills/`.
- **`constitution.py` & `agent_compiler.py`:** Include `Lessons Directory` (`specs/lessons`) alongside `Decisions Directory`.

## 2. Data Contracts & Dependencies

- **New dependencies:** None (100% stdlib + existing `pydantic` + `pyyaml`).
- **MCP surface:** Strictly unchanged at 11 `full` / 5 `core` tools.
- **Backward compatibility:** `paths.lessons_dir` is optional; missing `specs/lessons/` is a clean no-op.

## 3. Test Strategy

- `tests/test_lessons.py`: Unit & CLI tests for `LessonRecord`, ID allocation, `add`/`list`/`show`/`retire`/`promote` (with & without `--yes`), `scope:` matching, `dead_lesson_scope` verify findings, BM25 search (`kind="lesson"`), `ROADMAP.md` rendering, and 5-locale `render_lesson_document`.
- `tests/test_board_local.py`: Verify `lessons` payload in `build_local_board_data()`, fingerprint invalidation on `specs/lessons/` edits, and `Lessons` tab markup in board HTML/JS.
- `tests/test_mcp_server.py`: Verify `active_lessons` in `spechatch_context`, `kind="lesson"` search, and strict 11/5 MCP tool & schema char budgets.
- `tests/test_agents_market.py`: Verify `spechatch-lessons` and updated workflow skills across all 5 locales.
