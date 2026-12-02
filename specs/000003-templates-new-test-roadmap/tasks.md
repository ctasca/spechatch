# 000003 — Atomic Tasks

- [x] **T1 — Implement `src/spechatch/templates.py`:** Built-in templates for all 7 kinds (`spec`, `epic`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`, `code-review`) plus `paths.templates_dir` override resolution.
- [x] **T2 — Implement `src/spechatch/specs.py`:** Frontmatter parser, `SpecRecord`, SHA-256 `content_hash`, `tasks.md` progress counter, local counter allocator (+ `--offline` `DRAFT-` IDs), `discover_specs()`, and `create_spec()`.
- [x] **T3 — Implement `src/spechatch/runner.py`:** Deterministic spec validator (frontmatter, artifacts, Clarify/`[NEEDS CLARIFICATION]` linter, dead test-link check, `tests.required` gate) + optional `--run-linked` runner execution.
- [x] **T4 — Implement `src/spechatch/roadmap.py`:** Deterministic `SPECS-ROADMAP.md` renderer (Epics roll-up + Specs table with milestones & task progress), `sync_roadmap()`, and `diff_roadmap()`.
- [x] **T5 — Wire CLI subcommands in `src/spechatch/cli.py`:** `spechatch new`, `spechatch test`, and `spechatch roadmap sync|diff`.
- [x] **T6 — Write unit/CLI tests & dogfood:** Add all 4 test modules, run `uv run spechatch test` and `uv run spechatch roadmap sync` on this repo, and verify `make check` passes with 0 issues.
