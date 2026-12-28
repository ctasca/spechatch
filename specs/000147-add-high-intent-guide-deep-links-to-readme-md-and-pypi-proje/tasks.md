# 000147 — Atomic Tasks

- [x] **T1 — Add featured guide deep links to `README.md`:** Insert a concise **Featured Guides (`spechatch.dev`)** table under `## Documentation Guides` with descriptive links to all four core entry-point guides (plus `bundled-skills-and-rules`) while preserving existing GitHub `docs/*.md` links and the version badge.
- [x] **T2 — Update `[project.urls]` in `pyproject.toml`:** Point `Documentation` to `https://spechatch.dev/guides/getting-started/` and add concise PyPI-valid URL entries for all four core entry-point guides and `Changelog` alongside `Homepage`, `Repository`, and `Issues`.
- [x] **T3 — Add offline verification tests & run quality gates:** Create `tests/test_readme_and_pypi_links.py` covering AC-1..AC-3, run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
