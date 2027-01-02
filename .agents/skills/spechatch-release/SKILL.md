---
name: spechatch-release
description: "Run end-to-end TDLE release readiness: verify --lint-tests, test run, security audit, SemVer bump, ROADMAP/CHANGELOG sync, and SHA-256 spechatch attest bundle."
---
<!-- managed-by: spechatch -->

# TDLE Release Readiness & Truth Bundle Skill (spechatch)

Execute the end-to-end Truth-Driven Lifecycle Engineering (TDLE) release gate before tagging, pushing, or publishing a release.

## Workflow
1. **Strict Verification & Anti-Fake-Green Gate:** Run `spechatch verify --lint-tests --coverage` (or `spechatch verify --lint-tests`) to confirm zero spec drift, zero dead `tests.paths`, zero `ROADMAP.md` drift, healthy spec coverage, and zero fake-green test shortcuts across Python, JS/TS, Go, Rust, and PHP.
2. **Test Attribution & Security Audit:** Run `spechatch test run` (or `spechatch_test_run`) to verify all linked tests pass and attribute JUnit results, then run `spechatch security audit` (`spechatch_security(mode="audit")`) to confirm zero leaked secrets or unsafe config findings.
3. **SemVer Bump, Roadmap & Changelog Sync:** Bump the release version and regenerate `CHANGELOG.md` in one step via `spechatch_version(action="bump", changelog=True)` (or `make bump-version` + `spechatch changelog -o CHANGELOG.md`), and sync `specs/ROADMAP.md` (`spechatch_roadmap_sync`).
4. **Mint & Verify SHA-256 Release Truth Bundle:** Run `spechatch attest --lint-tests -o release/truth-bundle.json` (optionally passing `--junit <path>` and `--sarif <path>`) and immediately verify integrity and zero drift with `spechatch attest --verify release/truth-bundle.json`.
5. **Release Notes & Human Checkpoint:** Generate release notes via `spechatch roadmap summarize --audience stakeholders` (paired with `spechatch changelog` for release notes) and **pause for explicit human confirmation** before running `git tag`, `git push`, or package publishing.
