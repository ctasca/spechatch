# 000147 — Technical Plan

## 1. Architecture & Modules

This change is strictly confined to package metadata, repository documentation, and offline validation tests:

- `README.md`: Add a **Featured Guides (`spechatch.dev`)** table at the top of `## Documentation Guides` linking directly to the high-intent entry-point guides (`spec-driven-development-tools-compared`, `sync-cursor-claude-copilot-rules`, `prevent-ai-coding-agent-drift`, `retrospectives-and-planning-poker`, and `bundled-skills-and-rules`), keeping all existing `docs/*.md` links intact.
- `pyproject.toml`: Expand `[project.urls]` so PyPI surfaces `Documentation` (`https://spechatch.dev/guides/getting-started/`), the 4 core entry-point guides, `Changelog`, `Repository`, and `Issues` alongside `Homepage`.
- `tests/test_readme_and_pypi_links.py`: Offline pytest suite verifying canonical HTTPS deep links in both `README.md` and `pyproject.toml`.

## 2. Data Contracts & Dependencies

- Zero new runtime or dev dependencies.
- Uses Python standard library `tomllib`, `re`, and `pathlib` in tests.
- `[project.urls]` keys adhere to PEP 621 / PyPI Project-URL metadata conventions (`<= 32` chars per label, valid `https://` URLs with canonical trailing slashes for `spechatch.dev/guides/*/`).

## 3. Test Strategy

- `tests/test_readme_and_pypi_links.py`:
  - `test_readme_contains_featured_spechatch_dev_guide_deep_links`: Asserts all 4 required `spechatch.dev/guides/.../` URLs appear in `README.md` with descriptive Markdown anchor text and that existing `docs/*.md` links and the version badge remain present.
  - `test_pyproject_project_urls_contains_guide_deep_links`: Parses `pyproject.toml` via `tomllib` and asserts `Homepage`, `Documentation`, `Repository`, `Issues`, and all 4 required guide URLs are present, canonical HTTPS, and use concise PyPI-friendly labels (`<= 32` chars).
