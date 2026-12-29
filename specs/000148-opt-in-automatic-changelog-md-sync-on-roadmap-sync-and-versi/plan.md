# 000148 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/config.py`**:
   - Add `changelog_file: str = "CHANGELOG.md"` to `PathsConfig`.
   - Add `ChangelogConfig(BaseModel)` (`extra="forbid"`, `auto_sync: bool = False`) and attach `changelog: ChangelogConfig = Field(default_factory=ChangelogConfig)` on `ProjectConfig`.
2. **`src/spechatch/changelog.py`**:
   - Add `@dataclass(frozen=True) class ChangelogSyncResult` (`path: Path`, `changed: bool`, `release_count: int`, `dry_run: bool`).
   - Add `sync_changelog(config: ProjectConfig, cwd: Path, *, dry_run: bool = False) -> ChangelogSyncResult`:
     - Builds expected Markdown via `build_changelog(config, cwd)` + `render_changelog_markdown(report)`.
     - Resolves `target = cwd / config.paths.changelog_file`.
     - Compares normalized LF text (`\r\n` → `\n`) against existing `target` (if present).
     - Writes via `write_changelog(target, expected)` only when `changed and not dry_run`.
3. **`src/spechatch/verify.py`**:
   - When `config.changelog.auto_sync` is `True` and `check_roadmap` is `True`, compute expected changelog via `build_changelog()` + `render_changelog_markdown()`, compare normalized LF content against `cwd / config.paths.changelog_file`, and emit `VerifyFinding(code="changelog_drift", severity="error" if mode=="strict" else "warning", ...)` with remediation `Run 'spechatch changelog -o <changelog_file>' to update it.` if missing or stale.
4. **`src/spechatch/cli.py` & `src/spechatch/manpage.py`**:
   - Add mutually exclusive `--changelog` / `--no-changelog` (`dest="changelog", default=None`) to `roadmap sync` and `version bump` subparsers.
   - Resolve `should_sync_changelog = args.changelog if args.changelog is not None else config.changelog.auto_sync`.
   - Call `sync_changelog(config, cwd, dry_run=args.dry_run)` and report status in both human output and `--json` payloads.
   - Update `manpage.py` docs and regenerate `docs/cli-reference.md`.
5. **`src/spechatch/mcp_server.py`**:
   - Add `changelog: bool | None = None` to `spechatch_roadmap_sync` and `spechatch_version` with concise `>= 20`-char descriptions (within `<= 18,500`-char full schema budget).
   - Include `changelog_path`, `changelog_changed`, `changelog_synced` in the JSON response when `should_sync_changelog` is `True`.
6. **Dogfooding & Docs**:
   - Update `spechatch.project.yml` (`paths.changelog_file: CHANGELOG.md`, `changelog.auto_sync: false` or `true` — keep `false` by default or enable `true` for `spechatch` dogfooding) and `docs/project-config-reference.md`.

## 2. Data Contracts & Dependencies

- Zero new runtime dependencies.
- Backward-compatible YAML config (`paths.changelog_file` defaults to `"CHANGELOG.md"`, `changelog.auto_sync` defaults to `False`).
- MCP schema stays at **11 full / 5 core tools** within `18,500` / `8,500` char budgets.

## 3. Test Strategy

- `tests/test_changelog.py`:
  - Unit & CLI tests for `sync_changelog()`, `roadmap sync --changelog` / `--no-changelog` / `--dry-run`, `version bump --changelog` / `--no-changelog` / `--dry-run`, `changelog.auto_sync: true` vs `false` default, custom `paths.changelog_file`, and CRLF equality.
- `tests/test_verify.py`:
  - `changelog_drift` finding when `changelog.auto_sync: true` and `CHANGELOG.md` is missing or stale; zero findings when up to date (including CRLF line endings) or when `changelog.auto_sync: false`.
- `tests/test_mcp_server.py`:
  - `spechatch_roadmap_sync(changelog=True/False, dry_run=...)` and `spechatch_version(action="bump", changelog=True/False, dry_run=...)` plus existing schema budget & Glama TDQS tests.
- `tests/test_readme_docs.py`:
  - Confirms `docs/project-config-reference.md` and `docs/cli-reference.md` cover all new schema fields and CLI flags.
