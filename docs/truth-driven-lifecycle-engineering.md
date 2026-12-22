# Truth-Driven Lifecycle Engineering (TDLE) in SpecHatch

> **Other guides:** [Methodology & Philosophy](./methodology-and-philosophy.md) · [Getting Started](./getting-started.md) · [External Spec Linking](./external-spec-linking.md) · [AI Agent Security & Prompt-Injection Defense](./agent-security-and-prompt-injection.md) · [Project Config Reference](./project-config-reference.md) · [CLI Reference](./cli-reference.md)

**Truth-Driven Lifecycle Engineering (TDLE)** (`000114`, `HF-0020`) is SpecHatch's end-to-end engineering framework for keeping human teams and AI coding agents anchored to a **verifiable, tamper-evident Single Source of Truth (SSOT)** from initial specification through production release.

Where naive AI coding workflows produce "fake-green" tests (`assert True`, empty bodies, skipped assertions) and silent drift between docs, code, and shipped artifacts, SpecHatch enforces TDLE deterministically with **zero LLM calls**:

```mermaid
flowchart LR
    SSOT["Git-First SSOT<br/>specs/constitution.md<br/>DEC-* · specs/* · ROADMAP.md"]
    BDD["BDD Acceptance Criteria<br/>GIVEN / WHEN / THEN<br/>tests.paths attribution"]
    LINT["Anti-Fake-Green Linter<br/>verify.lint_tests / --lint-tests<br/>Python · JS/TS · Go · Rust · PHP"]
    GATE["Strict Verification<br/>spechatch verify --staged<br/>spechatch test run"]
    ATTEST["Release Truth Bundle<br/>spechatch attest -o truth.json<br/>spechatch attest --verify"]

    SSOT --> BDD --> LINT --> GATE --> ATTEST
```

---

## 1. The TDLE Pillar Alignment Matrix

| TDLE Pillar | How SpecHatch Implements It |
| :--- | :--- |
| **1. Git-First Single Source of Truth (SSOT)** | `spechatch.project.yml`, SHA-256-hashed `specs/constitution.md`, strict Pydantic frontmatter, `DEC-*` Architectural Decision Memory (including rejected alternatives), and auto-generated `specs/ROADMAP.md`. |
| **2. Multi-Harness Agent Governance** | 9-IDE Universal Agent Compiler (`spechatch agents sync` / `compile`), canonical command entrypoints (`forbid_raw`, `require_confirmation`), IDE sandbox policies (`spechatch sandbox compile`), and the native 11-tool MCP server (`spechatch mcp`). |
| **3. Drift & Scope Guards** | `spechatch clarify`, `spechatch inspect`, and `spechatch verify --staged` / `--diff <base>` (opt-in `verify.live_spec_drift`, `verify.strict_scope`, `DEC-*` governed-file checks, dead `tests.paths`, and roadmap drift). |
| **4. Polyglot Anti-"Fake-Green" Test Linting** | Opt-in `verify.lint_tests: true` / `spechatch verify --lint-tests` statically flags empty tests, trivial constant assertions, unconditional skips, zero-assertion tests, and syntax errors across **Python, JS/TS, Go, Rust, and PHP**. |
| **5. Human-Gated Lifecycle Checkpoints** | Human-only approvals (`approved`, `done`), post-merge living revisions (`spechatch revise`), and `spechatch test run` JUnit XML attribution + regression tracking in the Incubator. |
| **6. Tamper-Evident Release Truth Bundle** | `spechatch attest -o truth-bundle.json [--junit ...] [--sarif ...] [--lint-tests]` emits a deterministic SHA-256 JSON manifest (`schema_version: 1`); `spechatch attest --verify` detects both JSON tampering and repository drift. |

---

## 2. Polyglot Anti-"Fake-Green" Static Test Linter (`verify.lint_tests`)

AI coding agents occasionally satisfy a test-count requirement by generating hollow tests that always pass ("fake-green"). SpecHatch's zero-dependency static test linter (`src/spechatch/test_lint.py`) inspects linked test files (`tests.paths` across your specs) before they ever reach `main`.

### 2.1 Supported Languages (5 Ecosystems)

| Language | Matched Files | Analysis Engine |
| :--- | :--- | :--- |
| **Python** | `*.py` | Standard-library `ast` analyzer (pytest, unittest, helper `assert*`/`verify*`/`check*`/`expect*` calls) |
| **JavaScript / TypeScript** | `*.js`, `*.jsx`, `*.ts`, `*.tsx`, `*.mjs`, `*.cjs` | Static pattern analyzer (`test(...)`, `it(...)`, `expect(...)`, `assert.*`, `test.skip`, `it.skip`) |
| **Go** | `*_test.go` | Static analyzer (`func Test*(t *testing.T)`, `t.Error*`, `t.Fatal*`, `t.Skip*`, testify `assert.*`/`require.*`) |
| **Rust** | `*.rs` | Static analyzer (`#[test]`, `#[ignore]`, `assert!`, `assert_eq!`, `assert_ne!`, `#[should_panic]`) |
| **PHP** | `*.php` | Static analyzer (PHPUnit `test*` / `@test` / `#[Test]`, `$this->assert*`, `markTestSkipped`, Pest `test()`/`it()`/`expect()`) |

### 2.2 All 5 Anti-Fake-Green Lint Codes

| Code | What It Catches | Example |
| :--- | :--- | :--- |
| `fake_green_empty_test` | Test function/block contains only `pass`, `...`, comments, or a docstring | `def test_auth(): pass` |
| `fake_green_trivial_assert` | Constant tautological assertions that can never fail | `assert True`, `assert not False`, `expect(true).toBe(true)` |
| `fake_green_unconditional_skip` | Unconditional skip decorators or unguarded skip calls | `@pytest.mark.skip`, `pytest.skip(...)`, `it.skip(...)`, `t.Skip(...)`, `#[ignore]`, `$this->markTestSkipped(...)` |
| `fake_green_no_assertions` | Test body executes code without any assertion, `pytest.raises`, or helper check | `def test_parse(): parse("x")` |
| `fake_green_syntax_error` | Linked Python test file fails AST parsing | Malformed `.py` syntax in `tests.paths` |

### 2.3 Enabling & Running the Linter

`verify.lint_tests` defaults to `false` (opt-in) so existing repositories are never broken on upgrade. Enable it permanently or invoke it per-run:

```yaml
# spechatch.project.yml
verify:
  live_spec_drift: false
  strict_scope: false
  lint_tests: true
```

Or via CLI:

```bash
# Persist in spechatch.project.yml
spechatch config set verify.lint_tests true

# One-off run across all linked test files
spechatch verify --lint-tests

# Pre-commit / PR diff-scoped run (team-safe)
spechatch verify --staged --lint-tests
spechatch verify --diff origin/main --lint-tests
```

### 2.4 Team-Safe Diff Scoping (`--staged` & `--diff`) (`HF-0020`)

In multi-developer teams with legacy test suites, enabling `verify.lint_tests: true` should **never** block a developer's PR because of an unrelated old test file touched months ago.

- When you run `spechatch verify --staged` or `spechatch verify --diff <base>`, SpecHatch automatically restricts `lint_linked_tests()` to **only the test files modified in your staged set or diff** (`only_files` scoping).
- Running a full `spechatch verify` (without `--staged` / `--diff`) audits **all** linked test files across the repository (ideal for scheduled hygiene or release gates).

### 2.5 Explicit Inline Escape Hatch (`spechatch: allow-fake-green`)

Sometimes a smoke test genuinely only verifies that a function executes without raising, or a platform-specific test must be skipped intentionally. Suppress a specific test with an inline comment on the line immediately before or inside the test body:

```python
# spechatch: allow-fake-green: smoke test verifies CLI help exits without crashing
def test_cli_smoke():
    build_parser()
```

```typescript
// spechatch: allow-no-assert: verifies module imports cleanly
test('loads module without throwing', () => {
  initClient();
});
```

Both `spechatch: allow-fake-green` and `spechatch: allow-no-assert` (case-insensitive) are recognized across Python (`#`), JS/TS/Go/Rust/PHP (`//` or `/* ... */`). Every finding message emitted by `spechatch verify` reminds contributors of the exact opt-out comment syntax.

---

## 3. Deterministic Release Truth Bundle (`spechatch attest`)

`spechatch attest` captures a **cryptographically hashed snapshot** of your repository's entire SDD & verification state as a deterministic JSON manifest (`schema_version: 1`) signed with a top-level `bundle_sha256` digest.

### 3.1 Generating a Truth Bundle

```bash
# Print human-readable summary and write truth-bundle.json
spechatch attest -o truth-bundle.json

# Emit pure JSON to stdout (ideal for piping or CI logs)
spechatch attest --json

# Include anti-fake-green linting, JUnit test results, and SARIF security scans
spechatch attest \
  --lint-tests \
  --junit reports/junit.xml \
  --sarif reports/semgrep.sarif \
  -o release/truth-bundle.json
```

### 3.2 `TruthBundle` Schema (`schema_version: 1`)

Every generated JSON bundle contains:

| Top-Level Key | Contents |
| :--- | :--- |
| `schema_version` | `1` |
| `project`, `mode`, `locale`, `version`, `generated_at` | Project metadata, enforcement mode, active locale, SemVer version, and UTC ISO-8601 timestamp |
| `git` | `{ commit, branch, dirty }` repository state at attestation time |
| `constitution` | `{ path, exists, sha256 }` digest of `specs/constitution.md` |
| `roadmap` | `{ path, exists, sha256, has_drift }` digest and drift status of `specs/ROADMAP.md` |
| `decisions` | `{ total, active, records: [{ id, status, title, scope, content_sha256 }] }` |
| `specs` | `{ total, by_status, records: [{ id, kind, status, version, title, path, content_sha256, ac_checked, ac_total, tests_required, tests_paths, links }] }` |
| `verification` | `{ passed, findings_count, lint_tests_enabled, findings }` from `verify_repository()` |
| `junit` *(optional)* | `{ sources, cases, passed, failures, errors, skipped }` when `--junit` is provided |
| `sarif` *(optional)* | `{ sources, runs, findings_total, errors, warnings, notes }` when `--sarif` is provided |
| `bundle_sha256` | Deterministic SHA-256 hex digest of the canonical sorted-key payload (excluding `bundle_sha256` itself) |

### 3.3 Verifying a Truth Bundle (`spechatch attest --verify`)

```bash
# Verify bundle integrity (tamper detection) AND live repository drift
spechatch attest --verify release/truth-bundle.json

# Machine-readable verification output for CI
spechatch attest --verify release/truth-bundle.json --json
```

`spechatch attest --verify` checks two independent guarantees:
1. **Tamper Detection:** Recomputes `bundle_sha256` over the canonical JSON body and fails with a non-zero exit code if any single field (version, AC count, verification status, JUnit/SARIF summary, or spec hash) was altered after generation.
2. **Repository Drift Detection:** Re-hashes `specs/constitution.md`, `specs/ROADMAP.md`, all `DEC-*` decisions, and all `specs/*` on disk and reports any added, removed, or modified files since the bundle was minted.

---

## 4. Composing TDLE in CI/CD Pipelines

A complete TDLE GitHub Actions release job combines strict verification, anti-fake-green linting, JUnit test attribution, security scanning, and Release Truth Bundle attestation:

```yaml
- name: Run unit tests with JUnit report
  run: uv run --all-extras pytest --junitxml=reports/junit.xml

- name: Verify specs, roadmap drift & anti-fake-green tests
  run: uv run spechatch verify --lint-tests

- name: Generate & verify Release Truth Bundle
  run: |
    uv run spechatch attest \
      --lint-tests \
      --junit reports/junit.xml \
      -o release/truth-bundle.json
    uv run spechatch attest --verify release/truth-bundle.json
```

Upload `release/truth-bundle.json` as a build artifact (or attach it to your GitHub Release) so auditors, compliance teams, and downstream consumers have verifiable proof of every spec, decision, acceptance criterion, and test run behind the release.

> **Bundled AI Agent Core Skills:** Use **`/spechatch-review`** for deterministic spec-grounded PR/diff reviews (`spechatch verify --diff <base> --lint-tests`, BDD `AC-*` coverage, active `DEC-*` compliance, and `spechatch security audit`) and **`/spechatch-release`** to run the full TDLE release gate (`verify --lint-tests`, `test run`, `security audit`, SemVer bump, `CHANGELOG.md`, and `spechatch attest` + `--verify`) with a human checkpoint before tagging or pushing.

---

## 5. Related Guides

- [Methodology & Philosophy](./methodology-and-philosophy.md) — SDD, BDD (`GIVEN / WHEN / THEN`), and the conceptual foundations of TDLE
- [External Spec Linking](./external-spec-linking.md) — How external Jira/GitHub/Linear refs are embedded in `TruthBundle` (`specs.records[].links`)
- [Project Config Reference](./project-config-reference.md) — Full `verify:` (`live_spec_drift`, `strict_scope`, `lint_tests`) schema
- [Complete CLI Reference](./cli-reference.md) — Every flag and exit code for `spechatch verify` and `spechatch attest`
