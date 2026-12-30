---
id: BS-0011
kind: brainstorm
title: Structured Expected vs Current Drift Output with Commit SHA and Historical
  Version vs Live Invariants
status: done
created: 2026-12-29 09:50
updated: 2026-12-30 10:33
tests:
  required: false
promoted_to: '000155'
---
# BS-0011 — Structured Expected vs Current Drift Output with Commit SHA and Historical Version vs Live Invariants

## 1. Problem

Origin: independent external audit feedback on spec `000112` (`README.md` conciseness, version badge sync, and PyPI SEO keywords):
> *"Distinguish historical implementation version from live requirements, with expected/current values and exact commit in drift output."*

Two concrete gaps in SpecHatch's current auditability and spec semantics:

1. **Historical `version:` vs. Live Ongoing Invariants:**
   - Every shipped spec carries `version: <semver>` in frontmatter (e.g., `000112` has `version: 0.101.1`), representing the historical release when it was first implemented.
   - However, many shipped specs define **living invariants** that remain continuously enforced across every future release (e.g., `README.md <= 320 lines`, `README` badge matches current package version, MCP tool/schema character budgets, `SpechatchSettings`-only env access).
   - Without an explicit distinction between *"shipped in version X"* and *"continuously enforced live requirement"*, external auditors and teammates can mistake older specs (`v0.101.1`) for historical snapshots rather than active contracts.

2. **Drift Diagnostics Lack `expected` / `current` Values and Exact Commit SHA:**
   - Today, `spechatch verify` drift findings (`roadmap_drift`, `constitution_drift`, `upstream_needs_revalidation`, `live_spec_drift`, manifest/version mismatches) emit prose messages without structured `expected`, `current` (actual), or Git `commit` metadata.
   - In CI logs, PR reviews, and external audits, a finding like:
     `[FAIL] [roadmap_drift] specs/ROADMAP.md is out of date.`
     forces reviewers to dig manually to see *what* differed and *which exact commit* was evaluated.

## 2. Options Considered

1. **Option A — Minimal Output Enrichment Only (`verify` human + `--json`):**
   - Extend `VerifyFinding` in `src/spechatch/verify.py` with optional typed fields: `expected: str | None`, `current: str | None`, and `commit: str | None` (short/full `HEAD` SHA, plus offending commit SHA when available via `git log -1`).
   - Render them cleanly in terminal output (e.g. `expected=<val> | current=<val> | commit=<sha>`) and expose them in `--json` / MCP `spechatch_verify`.
   - Leave spec frontmatter untouched; clarify `version` vs live invariants in docs and `ROADMAP.md` legend only.
   - *Trade-off:* Zero schema migration, fast to ship, but machines/tools still cannot query which shipped specs represent ongoing live invariants.

2. **Option B — Structured Drift Diagnostics + Optional `lifecycle` / `invariant` Metadata (Recommended):**
   - Everything in Option A (`expected`, `current`, `commit` on `VerifyFinding` across human, `--json`, and MCP `spechatch_verify` outputs), **plus**:
   - Add an optional, backward-compatible frontmatter flag on `SpecFrontmatter` (e.g. `invariant: bool = False`, or `enforcement: Literal["point_in_time", "live_invariant"]`) so specs that govern ongoing contracts (like `000112`, MCP budget guards, security policies) explicitly declare themselves as **live invariants** while keeping `version:` clearly documented as `shipped_in` / historical release version.
   - Surface a subtle badge/indicator in `specs/ROADMAP.md` (or `spechatch understand` / Live Spec Board Inspector) distinguishing *"Shipped in v0.101.1 · Live Invariant"* from point-in-time historical specs.
   - *Trade-off:* Slightly broader touchpoints (`specs.py`, `verify.py`, `roadmap.py`, `understand.py`), but stays 100% backward-compatible (`default: false`) and directly answers both halves of the audit feedback.

3. **Option C — Rename `version:` to `implemented_in:` Across All Specs:**
   - Rename the frontmatter field globally.
   - *Rejected:* Breaking change across 225+ existing specs, Incubator DB schema, `changelog`, `roadmap`, and user repos.

## 3. Recommendation

Pursue **Option B** in two clean, backward-compatible slices (or one focused spec):
- **Slice 1 (High-impact, zero breaking changes):** Add `expected`, `current`, and `commit` to `VerifyFinding` and `VerifyReport` in `src/spechatch/verify.py`, populating them for `roadmap_drift` (expected vs current SHA-256 hash + diff line count), `constitution_drift` (expected vs current constitution hash), `upstream_needs_revalidation` (recorded vs current upstream hash + upstream commit), and `live_spec_drift`, and include `HEAD` commit SHA in `verify` header / JSON output.
- **Slice 2 (Spec clarity):** Add optional `invariant: bool = False` (or `requirement_scope`) to `SpecFrontmatter` and label `version` clearly as the historical implementation release in `spechatch understand`, `specs/ROADMAP.md` legend, and docs.

## 4. Open Questions

- Should `commit` on drift findings report `HEAD` SHA always, or also resolve the last commit that touched the drifted file (`git log -n 1 --format=%h -- <file>`) when inside a Git repo?
- For `VerifyFinding`, should `expected` and `current` be printed inline on the same line (`(expected=..., current=..., commit=...)`) or on a compact indented detail line for readability?
- Should the frontmatter field for live requirements be a boolean (`invariant: true`) or a richer enum (`requirement_type: live_invariant | historical`, default omitted)?
- Should `spechatch verify` also support an opt-in manifest/badge consistency check (e.g. `pyproject.toml` version vs `README.md` version badge) so synthetic version-bump drift is caught automatically by `spechatch verify`?

> Promoted to `000155` ([specs/000155-structured-expected-vs-current-drift-output-with-commit-sha/specification.md](specs/000155-structured-expected-vs-current-drift-output-with-commit-sha/specification.md)) on 2026-12-30 10:33.
