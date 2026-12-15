# Plan — 000092: `spechatch understand` & Core `spechatch-understand` Skill

## 1. Architecture & Modules

```text
spechatch understand <ID> [--audience technical|non-technical] [--format text|markdown|json] [--no-git]
        │
        ▼
src/spechatch/understand.py
  ├── resolve_spec_id() / discover_specs()     (from specs.py + resolve.py)
  ├── _parse_spec_sections() & _extract_acs()  (Markdown summary, plan highlights, GIVEN/WHEN/THEN ACs)
  ├── _collect_epic_children()                 (rolls up child specs when kind == "epic")
  ├── _collect_git_commits()                   (read-only `git log --numstat` matching spec ID)
  ├── _extract_code_surfaces()                 (reuses `hatch._extractor_by_extension()` on owned/changed files)
  ├── _count_linked_tests()                    (deterministic test-function counts in linked test files)
  └── render_understanding_report()            (audience: technical | non-technical; format: text | markdown | json)
```

- **`src/spechatch/understand.py` (new):** Evidence gathering, epic roll-up, Git forensics, code surface extraction, test counting, and audience/format renderers.
- **`src/spechatch/cli.py`:** Add `understand` subparser (`spec_id`, `--audience`, `--format`, `--no-git`) and `_cmd_understand()` handler.
- **`src/spechatch/agents.py` & `src/spechatch/config.py`:** Register `spechatch-understand` in `SKILL_CATALOG` (`tier="core"`), add to `AgentsConfig.skills` default list, and add localized `SKILL.md` rendering across all 5 locales.
- **`src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`, `spechatch.project.yml`:** CLI reference documentation and local dogfooding via `spechatch agents sync`.

## 2. Data Contracts & Dependencies

- **Pydantic models in `src/spechatch/understand.py`:**
  - `CommitEvidence(sha, date, author, subject, files_changed, insertions, deletions, files)`
  - `AcceptanceCriterionSummary(id, checked, text, outcome)`
  - `ChildSpecSummary(id, kind, title, status, version, ac_done, ac_total, summary)`
  - `TestFileSummary(path, test_count)`
  - `CodeSurfaceSummary(path, language, endpoints, commands, models, public_symbols)`
  - `UnderstandingReport(id, kind, title, status, version, epic_id, depends_on, authors, summary, plan_highlights, tasks_done, tasks_total, acceptance_criteria, children, files, contracts, decisions, code_surfaces, tests, commits, total_insertions, total_deletions)`
- **Dependencies:** Zero new third-party dependencies — reuses stdlib `subprocess`/`re`, existing `pydantic`, `spechatch.specs`, `spechatch.resolve`, and `spechatch.hatch`.

## 3. Test Strategy

- **`tests/test_understand.py` (new):**
  - AC-1: Technical output for a single spec/bugfix with owned files, extracted Python AST surfaces, linked tests, and real Git commits in a `tmp_path` repo.
  - AC-2: Non-technical output verifies plain-English `THEN` outcomes and asserts absence of file paths, diff stats, and raw symbol lists.
  - AC-3: Epic roll-up across multiple child specs aggregating ACs, files, commits, and tests.
  - AC-4: `--format json` validates against `UnderstandingReport.model_validate_json()`, and `--format markdown` validates Markdown headings/bullets.
  - AC-5: Unknown spec ID returns exit code `1`; non-Git directory and `--no-git` return exit code `0` with `commits == []`.
  - AC-7: Assert MCP server tool count remains `19`.
- **`tests/test_agents_sync.py` (updated):**
  - AC-6: Verify `spechatch-understand` is in `SKILL_CATALOG` with `tier="core"`, included in default `AgentsConfig.skills`, and synced across all 5 locales.
- Run `make check` (`ruff`, `mypy`, `pytest`) and `spechatch verify`.
