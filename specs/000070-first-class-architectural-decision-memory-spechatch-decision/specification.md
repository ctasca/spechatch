---
id: '000070'
kind: spec
title: First-class architectural decision memory (spechatch decisions and MCP context)
status: done
version: 0.65.0
authors:
  - ctasca
created: '2026-12-09 14:46'
updated: '2026-12-09 15:00'
files:
  - src/spechatch/decisions.py
  - src/spechatch/specs.py
  - src/spechatch/mcp_server.py
  - src/spechatch/verify.py
  - src/spechatch/cli.py
  - src/spechatch/completion.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
  - README.md
tests:
  required: true
  files:
    - tests/test_decisions.py
---

# 000070 — First-Class Architectural Decision Memory (`spechatch decisions` & MCP Context)

## 1. Problem Statement

Specifications capture *what* to build, but fresh AI coding agent sessions routinely undo deliberate engineering choices because they cannot see *why* an approach was chosen and *which alternatives were explicitly rejected*. When decision rationale is buried inside closed PR comments or dozens of historical specs, a new agent session only sees the current code, assumes an alternative pattern is cleaner, and silently reverts a hard-won architectural constraint while all unit tests still pass.

At the same time, blindly dumping every historical decision ever made into an agent's prompt bloats context with stale decisions from months ago.

Adding **first-class, lifecycle-managed architectural decision memory** to `spechatch` lets teams record structured `decisions:` entries directly in spec frontmatter (`choice`, `rejected`, `reason`, `scope`, `status`, `superseded_by`), manage them via `spechatch decisions`, surface only **`active`** decisions automatically in `spechatch_context` (MCP), and warn developers/agents during `spechatch verify --staged` when staged changes touch a file governed by an active decision.

## 2. Scope & Contract

### 2.1. Structured Frontmatter Schema (`decisions:`)

Any spec document (`epic`, `spec`, `bugfix`, `hotfix`, etc.) may optionally include a `decisions:` list in its YAML frontmatter. Existing specs without `decisions:` continue to parse identically with an empty list.

```yaml
decisions:
  - id: DEC-001
    status: active          # active | superseded | deprecated (default: active)
    choice: "Read runtime env vars via SpechatchSettings (get_settings())"
    rejected:
      - "Direct os.getenv() / os.environ lookups"
    reason: "Centralizes validation, typed defaults, and test isolation"
    scope:
      - "src/spechatch/**"
    superseded_by: null     # optional decision ID when status == superseded
```

- `rejected` accepts either a single string (normalized to a 1-element list) or a list of strings (default: `[]`).
- `scope` accepts either a single glob/path string or a list of repo-relative path/glob patterns (default: `[]`, meaning project-wide).
- `id` must be a non-empty string (auto-allocated as `DEC-001`, `DEC-002`, ... when omitted in `spechatch decisions add`).

### 2.2. CLI Surface (`spechatch decisions`)

```bash
# List decisions across all specs (defaults to --status active)
spechatch decisions list [--status active|superseded|deprecated|all] [--file PATH] [--spec SPEC_ID] [--json]

# Record a new active decision in a spec's YAML frontmatter
spechatch decisions add SPEC_ID \
  --choice "..." \
  --reason "..." \
  [--rejected "..."]... \
  [--scope "src/..."]... \
  [--id DEC-001]

# Supersede an existing decision (sets status: superseded and superseded_by: <NEW_ID>)
spechatch decisions supersede DEC_ID --by NEW_DEC_ID
```

- `--rejected` and `--scope` are repeatable flags.
- `spechatch decisions add` auto-allocates the next monotonic `DEC-NNN` ID across all discovered specs if `--id` is omitted, rejects duplicate IDs with exit code `1`, and preserves the spec's existing frontmatter and Markdown body.
- `spechatch decisions supersede DEC_ID --by NEW_DEC_ID` verifies both `DEC_ID` and `NEW_DEC_ID` exist (and `DEC_ID != NEW_DEC_ID`), updates `DEC_ID` in place inside its owning spec's frontmatter (`status: superseded`, `superseded_by: NEW_DEC_ID`), and fails with exit code `1` on unknown IDs.
- `spechatch decisions list --file PATH` returns all matching decisions whose `scope` is empty (project-wide) OR whose `scope` glob matches `PATH` via `fnmatch`.

### 2.3. MCP `spechatch_context` Surfacing

`SpechatchMCPToolset.context()` (`spechatch_context` MCP tool — no new MCP tools added, keeping the 19-tool surface unchanged) includes an **`active_decisions`** list in its returned JSON payload:

- Contains **only** decisions with `status == "active"` (superseded and deprecated decisions are excluded so stale history never pollutes agent prompts).
- Each entry includes: `id`, `spec_id`, `choice`, `rejected`, `reason`, `scope`, and (when `spec_id` is passed to `spechatch_context`) a boolean `matches_spec_scope` indicating whether the decision is project-wide or overlaps the requested spec's `files`/`contracts`.
- Ordered with scope-matching decisions first when `spec_id` is provided, then by `id`.

### 2.4. Verification & Pre-Commit Integration (`spechatch verify`)

`verify_repository()` in `src/spechatch/verify.py` adds two deterministic checks:

1. **Decision integrity validation (errors):**
   - `duplicate_decision_id` (`severity="error"`): Two or more decisions across the repository share the same `id`.
   - `dangling_decision_supersedes` (`severity="error"`): A decision declares `superseded_by: <ID>` referencing a decision ID that does not exist anywhere in `specs/`.
2. **Staged-file active decision reminder (warning — non-blocking):**
   - When `--staged` is used and a staged file matches an `active` decision's non-empty `scope` pattern, emit a `VerifyFinding(code="active_decision_scope", severity="warning", ...)` summarizing the decision ID, `choice`, `rejected`, and `reason`. Because its severity is `"warning"`, it informs the developer/agent without blocking valid commits.

### 2.5. Design Invariants & Edge Cases

1. **Backward compatibility:** Existing specs without `decisions:` parse cleanly with `decisions=[]`, and `spechatch_context` returns `"active_decisions": []` when none are defined.
2. **Malformed frontmatter entries:** Invalid `decisions` entries (missing required `id`, `choice`, or `reason`, or invalid `status`) are surfaced cleanly as parse/validation findings rather than crashing discovery.
3. **YAML preservation:** Adding or superseding a decision rewrites only the spec's YAML frontmatter block cleanly while leaving the Markdown body untouched.
4. **No external dependencies:** Pure Python + Pydantic + PyYAML + `fnmatch`; works 100% locally in Git with zero server dependencies.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a spec with a `decisions:` list in YAML frontmatter (including `active`, `superseded`, and `deprecated` entries), **WHEN** `discover_specs()` parses the repository, **THEN** each decision is loaded as a typed `DecisionRecord` with normalized `rejected` and `scope` lists, and existing specs without `decisions:` default to `[]`.
- [x] **AC-2:** **GIVEN** a repository with specs, **WHEN** the user runs `spechatch decisions add SPEC_ID --choice ... --reason ... --rejected ... --scope ...`, **THEN** the decision is persisted in that spec's YAML frontmatter with an auto-allocated `DEC-NNN` ID (or explicit `--id`), duplicate IDs exit `1`, and the spec body is preserved intact.
- [x] **AC-3:** **GIVEN** two decisions `DEC-001` and `DEC-002`, **WHEN** the user runs `spechatch decisions supersede DEC-001 --by DEC-002`, **THEN** `DEC-001` is updated in place to `status: superseded` with `superseded_by: DEC-002`; unknown IDs or self-superseding exit `1` with a clear error.
- [x] **AC-4:** **GIVEN** active, superseded, and file-scoped decisions across specs, **WHEN** the user runs `spechatch decisions list` with `--status`, `--file`, `--spec`, or `--json`, **THEN** only matching decisions are returned (defaulting to `active` only, with `--file` matching glob `scope` and project-wide entries).
- [x] **AC-5:** **GIVEN** active and superseded decisions across specs, **WHEN** an AI agent calls `spechatch_context` (with or without `spec_id`), **THEN** `active_decisions` contains only `status == "active"` entries, excludes superseded/deprecated entries, and sets `matches_spec_scope` accurately when `spec_id` is supplied.
- [x] **AC-6:** **GIVEN** duplicate decision IDs, dangling `superseded_by` references, or staged edits to files matching an active decision's `scope`, **WHEN** `spechatch verify` / `spechatch verify --staged` runs, **THEN** integrity errors fail verification (`duplicate_decision_id`, `dangling_decision_supersedes`), while staged scope matches emit non-blocking `active_decision_scope` warnings; and `make check` + `spechatch verify` pass with 0 issues.

## 4. Out of Scope

- Adding new MCP tool names beyond the existing 19 tools (decision memory is delivered through `spechatch_context` to keep the MCP tool surface lean and compatible with external policy descriptors like HOL Guard).
- Automatic LLM-based extraction of decisions from git commit messages or PR comments.
