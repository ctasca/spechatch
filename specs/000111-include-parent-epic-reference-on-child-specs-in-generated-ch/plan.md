# 000111 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/changelog.py`:**
  - Add `epic_id: str | None = None` and `epic_link: str | None = None` to `ChangelogEntry` and emit both in `ChangelogEntry.to_dict()`.
  - In `build_changelog`:
    - Build an `epic_links: dict[str, str]` lookup mapping each discovered `spec.id` (for `spec.kind == "epic"` or any spec matching `epic_id`) to `_relative_link(spec.primary_file, base_dir)`.
    - For each spec with `spec.epic_id` (and `spec.epic_id != spec.id`), set `epic_id=spec.epic_id` and `epic_link=epic_links.get(spec.epic_id)`.
  - In `_render_entries`:
    - Format `epic_badge`:
      - `f" ([{entry.epic_id}]({entry.epic_link}))"` when both `epic_id` and `epic_link` are set.
      - `f" ({entry.epic_id})"` when `epic_id` is set and `epic_link` is `None`.
      - `""` otherwise.
    - Emit `f"- **{entry.spec_id}**{epic_badge}: {entry.title} ([{entry.spec_id}]({entry.link}))"`.
- **`CHANGELOG.md`:**
  - Regenerate via `uv run spechatch changelog -o CHANGELOG.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero CLI flag or MCP schema changes.
- Additive fields on `ChangelogEntry.to_dict()`: `"epic_id": str | None` and `"epic_link": str | None`.

## 3. Test Strategy

- **`tests/test_changelog.py`:** Add tests verifying:
  - Child spec with existing parent epic renders clickable `([E-0001](...))` badge in Markdown and sets `epic_id` + `epic_link` in `--json` (AC-1, AC-4).
  - Child spec with missing parent epic falls back to `(E-9999)` cleanly (AC-2).
  - Standalone spec and epic itself render unchanged without self-badges (AC-3).
  - Relative links work properly with nested `-o docs/CHANGELOG.md` output paths.
- **`make check` & `spechatch verify`:** Verify zero regressions (AC-5).
