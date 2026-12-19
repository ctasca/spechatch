# 000111 — Atomic Tasks

- [x] **T1 — Add Parent Epic Reference to Changelog Builder & Renderer (`src/spechatch/changelog.py`):** Extend `ChangelogEntry` with `epic_id` and `epic_link`, resolve relative epic links in `build_changelog`, and render the parent epic badge in `_render_entries`.
- [x] **T2 — Add Tests (`tests/test_changelog.py`):** Cover AC-1 through AC-4 including clickable epic link, missing-epic fallback, standalone/self-epic preservation, JSON payload, and nested `-o` output path.
- [x] **T3 — Regenerate `CHANGELOG.md`, Verify & Sync:** Regenerate `CHANGELOG.md`, run `spechatch verify`, bump minor version via `spechatch_version`, sync `ROADMAP.md`, and run `make check` (after confirmation).
