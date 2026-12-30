# 000155 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/verify.py` (Structured Drift & Git Commit Helpers):**
   - Add small, fail-open Git helpers:
     - `_get_head_short_sha(cwd: Path) -> str | None`: runs `git rev-parse --short HEAD`; returns `None` on non-zero exit (non-Git repo, unborn branch, missing `git`).
     - `_get_file_last_commit(cwd: Path, path: Path, cache: dict[str, str | None]) -> str | None`: checks `git status --porcelain -- <rel>` first (returns `"uncommitted"` if dirty), otherwise `git log -n 1 --format=%h -- <rel>`, memoized per relative path.
     - `_short_sha256(text: str) -> str`: returns `sha256:<first-12-hex-chars>` for deterministic, compact expected/current comparison.
   - Extend `VerifyFinding` with optional fields `expected: str | None = None`, `current: str | None = None`, `commit: str | None = None`.
   - Extend `VerifyReport` with `commit: str | None = None`.
   - Populate structured fields in `verify_repository()` and `detect_spec_drift()`:
     - `roadmap_drift`: compute `expected` (`sha256:...`), `current` (`sha256:...` or `"missing"`, plus diff line count from `diff_roadmap`), `commit=None`.
     - `changelog_drift`: compute `expected` / `current` short hashes (or `"missing"`), `commit=None`.
     - `upstream_needs_revalidation`: format recorded vs. live upstream short hashes (`<up_id>=<hash12>`), populate `commit` from `_get_file_last_commit()` on the first changed upstream spec file.
     - `spec_drift` / `living_spec_drift`: populate `expected` and `current` strings, `commit=None`.
     - `agent_compiler_drift`: populate `expected` / `current` short hashes (or `"missing"`), `commit=None`.

2. **`src/spechatch/cli/quality.py` (Terminal Rendering):**
   - In `_cmd_verify()`, when a finding has any of `expected`, `current`, or `commit`, print an indented detail line:
     `       expected=<val> | current=<val>` (and `| commit=<sha>` when `finding.commit` is set).
   - Append `, commit=<sha>` to the final `Verify PASSED/FAILED: ...` summary line when `report.commit` is not `None`.

3. **`src/spechatch/specs.py` (Live Invariant Frontmatter):**
   - Add `invariant: bool = False` to `SpecFrontmatter` with a strict boolean validator (rejecting non-bools like strings/ints/dicts while allowing omitted/`None` → `False`).
   - Add `invariant: bool = False` to `SpecRecord` and propagate it in `discover_specs()`.

4. **`src/spechatch/roadmap.py` (Roadmap Clarity):**
   - Append `" · live invariant"` badge after the title link for specs with `spec.invariant is True` (alongside existing `· ⚠ stale` badge).
   - Include a concise legend line beneath the header noting that `version` indicates the historical release in which a spec was shipped and `live invariant` marks continuously enforced contracts (only when at least one invariant spec exists, or always in the legend? Let's check existing roadmap tests to avoid breaking strict snapshot assertions!).

5. **`src/spechatch/understand.py` (Comprehension Clarity):**
   - Add `invariant: bool = False` to `UnderstandingReport` and `ChildSpecSummary`.
   - Propagate `spec.invariant` in `build_understanding_report()`.
   - In `_render_technical()`: show `shipped_in=v<ver>` (when `version` is set) and `scope=live_invariant` (when `invariant` is `True`).
   - In `_render_non_technical()`: show `Status: <status> (shipped in v<ver> · Live Invariant)` when `invariant` is `True` (or `(shipped in v<ver>)` when `version` is set).

## 2. Data Contracts & Dependencies

- **Pydantic Models (100% additive, backward-compatible):**
  - `VerifyReport.commit: str | None = None`
  - `VerifyFinding.expected: str | None = None`
  - `VerifyFinding.current: str | None = None`
  - `VerifyFinding.commit: str | None = None`
  - `SpecFrontmatter.invariant: bool = False`
  - `SpecRecord.invariant: bool = False`
  - `UnderstandingReport.invariant: bool = False`
  - `ChildSpecSummary.invariant: bool = False`
- **Zero new dependencies:** Uses stdlib `hashlib` and `subprocess` (`git`), fully offline-first and Windows-safe (`as_posix()`).
- **MCP Surface:** `spechatch_verify` returns `report.model_dump(mode="json")`, so all new fields surface automatically without touching MCP tool definitions or schema budgets.

## 3. Test Strategy

- **New dedicated test suite:** `tests/test_structured_drift_and_invariants.py` covering:
  - `AC-1`: `roadmap_drift` + `changelog_drift` structured `expected`/`current`, report-level `HEAD` `commit`, CLI text & `--json` output, and MCP `spechatch_verify` payload.
  - `AC-2`: `upstream_needs_revalidation` with committed upstream change (exact short SHA) and uncommitted working-tree upstream change (`"uncommitted"`).
  - `AC-3`: `spec_drift` and `living_spec_drift` structured `expected`/`current` with `finding.commit is None`.
  - `AC-4`: Non-Git directory fail-open (`report.commit is None`, no `VerifyError`).
  - `AC-5`: `SpecFrontmatter` / `discover_specs()` parsing `invariant: true`, default `False`, and rejecting invalid non-bool values.
  - `AC-6`: `render_roadmap()` badge + `spechatch understand` (`technical`, `non-technical`, `json`) distinguishing historical shipped version vs. live invariant.
- **Regression check:** Run full `make lint`, `make typecheck`, and `spechatch_test_run` (including existing `tests/test_verify*.py`, `tests/test_roadmap*.py`, `tests/test_understand*.py`).
