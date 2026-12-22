# 000126 — Atomic Tasks

- [x] **T1 — Harden GitHub workflows and Dockerfile (`Pinned-Dependencies`, `SAST`, `Signed-Releases`, `Packaging`):** SHA-pin `.github/workflows/ci.yml` and `.github/workflows/release.yml`, add SLSA provenance + `pypa/gh-action-pypi-publish`, add `.github/workflows/codeql.yml`, and digest-pin `Dockerfile`.
- [x] **T2 — Add OpenSSF Best Practices badge and governance/AI-readiness files:** Add badge `18542` to `README.md` and create `AGENTS.md`, `GOVERNANCE.md`, `SUPPORT.md`, and `.github/CODEOWNERS`.
- [x] **T3 — Add automated tests and verify quality gates:** Add `tests/test_supply_chain_and_governance.py` and run `make lint`, `make typecheck`, and `spechatch_test_run`.
