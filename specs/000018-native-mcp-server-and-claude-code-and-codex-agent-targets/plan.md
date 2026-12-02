# 000018 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/agents.py`**:
  - Add `AVAILABLE_TARGETS: tuple[str, ...] = ("antigravity", "cursor", "claude", "codex")`.
  - Add helper `_strip_frontmatter(markdown: str) -> str` to cleanly strip YAML frontmatter (`--- ... ---`) and `MANAGED_MARKER` when consolidating rule files into `CLAUDE.md` / `AGENTS.md`.
  - Add `_render_consolidated_instructions(config: ProjectConfig, projected_rules: dict[str, str], *, heading: str) -> str` producing deterministic, `MANAGED_MARKER`-tagged Markdown with:
    - Project SDD layout (`constitution.md`, `ROADMAP.md`, `specs_dir`, `mode`, `locale`)
    - Canonical project commands (`_format_commands_block`)
    - Every rule in `sorted(projected_rules.items())` as a dedicated `## <rule-stem>` section.
  - Extend `sync_skills` to mirror skills into `.claude/skills/<skill>/SKILL.md` when `"claude"` is in `config.agents.targets`.
  - Extend `sync_rules` to write `CLAUDE.md` when `"claude"` is in `config.agents.targets` and `AGENTS.md` when `"codex"` is in `config.agents.targets` via `_write_managed_file`.
  - Extend `list_skills` and `list_rules` to include `.claude/skills/*/SKILL.md`, `CLAUDE.md`, and `AGENTS.md` statuses when enabled.
- **`src/spechatch/mcp_server.py`** (new module):
  - `MCPServerError(Exception)` for missing optional `[mcp]` dependency or configuration errors.
  - `SpechatchMCPToolset`:
    - Holds `cwd: Path`, `config_path: Path | None`, `global_env: Path | None`.
    - Resource methods: `read_constitution() -> str`, `read_roadmap() -> str`, `read_config() -> str`.
    - Local-first tool methods: `context(...)`, `list_specs(...)`, `new_spec(...)`, `step(...)`, `verify(...)`, `roadmap_sync(...)`.
    - Remote incubator tool methods: `claim(...)`, `revise(...)`, `epic_status(...)`, `epic_next(...)`.
    - All tool methods return JSON-serializable `dict[str, Any]` payloads.
  - `create_mcp_server(cwd: Path, *, config_path: Path | None = None, global_env: Path | None = None) -> Any`:
    - Lazily imports `FastMCP` from `mcp.server.fastmcp` (raising `MCPServerError` with install hint if missing).
    - Registers all 3 resources (`spechatch://constitution`, `spechatch://roadmap`, `spechatch://config`) and 10 tools on the `FastMCP("spechatch")` instance.
  - `run_mcp_server(..., transport: Literal["stdio", "streamable-http"] = "stdio", host: str = "127.0.0.1", port: int = 8788) -> None`.
- **`src/spechatch/cli.py`**:
  - Add `"mcp"` to `LOCAL_COMMANDS`.
  - Register `spechatch mcp [--transport stdio|streamable-http] [--host 127.0.0.1] [--port 8788]` in `build_parser()`.
  - Implement `_cmd_mcp(args, cwd, global_env=...)` calling `run_mcp_server(...)` and catching `MCPServerError` with exit code `1`.
- **`pyproject.toml`**:
  - Add `[project.optional-dependencies] mcp = ["mcp>=1.0.0"]` (after user confirmation before `uv add`).
- **`README.md`**:
  - Document `claude` and `codex` targets under `agents` / `spechatch.project.yml`.
  - Add `spechatch mcp` CLI reference and example MCP client configuration snippet.

## 2. Data Contracts & Dependencies

- Core package dependencies remain unchanged (`pydantic-settings`, `pyyaml`).
- Optional extra `[mcp]`: `mcp>=1.0.0` (installed via `uv sync --extra mcp` or `pip install spechatch[mcp]`).
- `spechatch.project.yml`: `agents.targets` now supports `antigravity`, `cursor`, `claude`, `codex`.

## 3. Test Strategy

- `tests/test_agents_claude_codex.py`:
  - `sync_skills` + `sync_rules` with `targets=["antigravity", "claude", "codex"]` creates `.claude/skills/*/SKILL.md`, `CLAUDE.md`, and `AGENTS.md` with `MANAGED_MARKER`.
  - Unmanaged `CLAUDE.md` / `AGENTS.md` skipped without `--force` and overwritten with `--force`.
  - `--dry-run` / `--diff` produce diffs without touching disk.
  - `list_skills` / `list_rules` report `missing`, `synced`, `drifted`, and `unmanaged` accurately.
- `tests/test_mcp_server.py`:
  - Direct unit tests of `SpechatchMCPToolset` resources (`constitution`, `roadmap`, `config`) and all local tools (`context`, `list_specs`, `new_spec`, `step`, `verify`, `roadmap_sync`) in a `tmp_path` repo with zero incubator server.
  - Remote tool tests (`claim`, `revise`, `epic_status`, `epic_next`, `context(remote=True)`, `new_spec(remote=True)`) bridged against FastAPI `TestClient` (same sandbox-safe pattern as `test_cli_coordination_and_sync.py`).
  - `spechatch mcp` CLI test when `mcp` package is absent (verifies exit code `1` and install hint).
- `tests/test_cli_help_and_man.py` & `tests/test_readme_docs.py`:
  - Verifies `mcp` is classified in `LOCAL_COMMANDS`, renders as a man page, and is documented in `README.md`.
