# 000062 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/agent_compiler.py`**
   - Add `ImportItemResult` and `ImportReport` Pydantic models.
   - Add `_slugify_canonical_name(raw: str) -> str` for normalizing arbitrary brownfield filenames.
   - Add per-IDE reverse-parsers (`_parse_antigravity_sources`, `_parse_cursor_sources`, `_parse_claude_sources`, `_parse_copilot_sources`, `_parse_windsurf_sources`, `_parse_cline_sources`, `_parse_roo_sources`, `_parse_continue_sources`).
   - Add `_render_canonical_rule_markdown(rule: CanonicalRule) -> str` to serialize normalized canonical frontmatter + body cleanly.
   - Add `import_agent_sources(config, cwd, *, source="auto", dry_run=False, force=False) -> ImportReport` with managed-file skipping, body-hash/name deduplication, Layer 1 security gate, and safe `--force`/`--dry-run` writing.
2. **`src/spechatch/cli.py` (+ `docs/cli-reference.md`)**
   - Add `import` subcommand under `agents_sub` (`spechatch agents import [--from SOURCE] [--dry-run] [--force]`).
   - Regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- **CLI:** `spechatch agents import [--from auto|antigravity|cursor|claude|copilot|windsurf|cline|roo|continue] [--dry-run] [--force]`
- **No new external dependencies.**

## 3. Test Strategy

- `tests/test_agent_compiler.py`:
  - End-to-end brownfield import → `spechatch agents sync` → `spechatch agents check` (`0` drift).
  - Deduplication across `.agents/rules/` + `.cursor/rules/` and skipping `<!-- managed-by: spechatch -->` files.
  - Security gate blocking prompt-injection/secret rule with zero disk writes.
  - `--dry-run` (zero writes) and `--force` overwrite behavior.
- `tests/test_readme_docs.py`: verifies `docs/cli-reference.md` matches `cli.py`.
