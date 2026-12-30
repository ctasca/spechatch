# 000155 — Atomic Tasks

- [x] **T1 — Structured drift fields & Git commit helpers in `verify.py`:** Add `commit` to `VerifyReport`, `expected`/`current`/`commit` to `VerifyFinding`, fail-open Git helpers, and populate structured drift metadata for `roadmap_drift`, `changelog_drift`, `upstream_needs_revalidation`, `spec_drift`, `living_spec_drift`, and `agent_compiler_drift`.
- [x] **T2 — Terminal rendering in `cli/quality.py`:** Render indented `expected=... | current=... | commit=...` detail lines and report-level `commit=<sha>` in `spechatch verify` output.
- [x] **T3 — `invariant` frontmatter & rendering in `specs.py`, `roadmap.py`, and `understand.py`:** Add `invariant: bool = False` to `SpecFrontmatter`, `SpecRecord`, and `UnderstandingReport`/`ChildSpecSummary`, surface the `live invariant` badge in `ROADMAP.md`, and label historical shipped `version` vs. live invariant in `spechatch understand`.
- [x] **T4 — Tests & quality gates:** Add `tests/test_structured_drift_and_invariants.py` covering AC-1 through AC-6, run `make lint`, `make typecheck`, `spechatch_test_run`, `spechatch_roadmap_sync`, and verify `spechatch_verify`.
