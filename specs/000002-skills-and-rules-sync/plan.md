# 000002 — Technical Plan

## 1. Architecture & Modules

```text
src/spechatch/
├── agents.py      # Skill & rule pack renderers, diff/status inspection, non-destructive syncer, Cursor mirror
└── cli.py         # Add `skills list|sync`, `rules list|sync`, `agents list|sync` subcommands
```

No new third-party dependencies are required (`difflib`, `pathlib`, `argparse`, `pydantic` are already available).

## 2. Core Contracts (`src/spechatch/agents.py`)

- `MANAGED_MARKER = "<!-- managed-by: spechatch -->"`
- `AVAILABLE_SKILLS: tuple[str, ...] = ("spechatch-driven-development", "spechatch-context", "spechatch-sync-cursor")`
- `AVAILABLE_RULE_PACKS: tuple[str, ...] = ("spechatch-core", "gitflow", "quality-gate", "release")`
- `SyncAction = Literal["create", "update", "unchanged", "delete", "skipped_unmanaged"]`
- `FileStatus = Literal["synced", "drifted", "missing", "unmanaged"]`
- `SyncItemResult(BaseModel)`:
  - `path: Path`
  - `action: SyncAction`
  - `diff: str | None = None`
- `SyncReport(BaseModel)`:
  - `items: list[SyncItemResult]`
- `AgentAssetStatus(BaseModel)`:
  - `name: str`
  - `kind: Literal["skill", "rule"]`
  - `path: Path`
  - `status: FileStatus`
- Public functions:
  - `render_skill(name: str, config: ProjectConfig) -> str`
  - `render_rule_pack(pack: str, config: ProjectConfig) -> dict[str, str]` (filename → markdown)
  - `render_command_entrypoints_rule(config: ProjectConfig) -> str | None`
  - `sync_skills(config: ProjectConfig, cwd: Path, *, dry_run: bool = False, show_diff: bool = False, force: bool = False) -> SyncReport`
  - `sync_rules(config: ProjectConfig, cwd: Path, *, dry_run: bool = False, show_diff: bool = False, force: bool = False) -> SyncReport`
  - `list_skills(config: ProjectConfig, cwd: Path) -> list[AgentAssetStatus]`
  - `list_rules(config: ProjectConfig, cwd: Path) -> list[AgentAssetStatus]`

## 3. Non-Destructive Sync & Cursor Mirroring Logic

1. **Managed Write:**
   - If file does not exist → `create`
   - If file exists and content is identical → `unchanged`
   - If file exists, contains `MANAGED_MARKER` (or `force=True`) → `update`
   - If file exists and does NOT contain `MANAGED_MARKER` and `force=False` → `skipped_unmanaged`
2. **Cursor Mirror (`cursor` in `config.agents.targets`):**
   - Collect all `.agents/rules/*.md` (including any newly rendered managed rules in dry-run memory view, plus existing custom rules on disk).
   - For each `<stem>.md`, target `.cursor/rules/<stem>.mdc` with identical content (`create` / `update` / `unchanged`).
   - For any existing `.cursor/rules/<stem>.mdc` where `<stem>.md` does not exist in `.agents/rules/`, mark `delete` (and unlink unless `dry_run=True`).

## 4. CLI Contract (`src/spechatch/cli.py`)

```text
spechatch skills list
spechatch skills sync [--dry-run] [--diff] [--force]
spechatch rules list
spechatch rules sync [--dry-run] [--diff] [--force]
spechatch agents list
spechatch agents sync [--dry-run] [--diff] [--force]
```

## 5. Test Strategy
- `tests/test_agents_sync.py`: skill/rule rendering interpolation (`paths`, `commands`, `statuses`), non-destructive protection of unmanaged files, `--force` override, `--dry-run` / `--diff` no-write guarantee, idempotency, Cursor mirror create/update/prune, unknown skill/pack error handling.
- `tests/test_cli_skills_rules.py`: end-to-end CLI tests for `skills list|sync`, `rules list|sync`, `agents list|sync`, missing config error.
