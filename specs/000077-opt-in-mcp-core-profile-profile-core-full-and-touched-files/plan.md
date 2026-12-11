# 000077 — Technical Plan

## 1. Architecture & Modules

### `src/spechatch/settings.py`
- Define `MCPProfile = Literal["full", "core"]` (or inline `Literal["full", "core"]`).
- Add `mcp_profile: Literal["full", "core"] = "full"` to `SpechatchSettings`.
- Mirror `mcp_profile: Literal["full", "core"] | None = None` in `_OptionalSettingsFields` so layered `.env` and `SPECHATCH_<PREFIX>_MCP_PROFILE` resolution works identically to all other settings.

### `src/spechatch/mcp_server.py`
- Define module-level constants:
  - `VALID_MCP_PROFILES: tuple[str, ...] = ("full", "core")`
  - `MCP_CORE_TOOLS: frozenset[str] = frozenset({"spechatch_context", "spechatch_new_spec", "spechatch_clarify", "spechatch_verify", "spechatch_roadmap_sync"})`
- Add helper `_resolve_mcp_profile(profile: str | None, *, cwd: Path, global_env: Path | None) -> Literal["full", "core"]`:
  - If `profile is not None`, validate it is in `("full", "core")` (raising `MCPServerError` otherwise) and return it.
  - Otherwise load `load_settings(cwd=cwd, global_env=global_env).mcp_profile` (catching `ValidationError` and wrapping in `MCPServerError` for clean CLI reporting).
- Update `SpechatchMCPToolset.context(self, *, spec_id: str | None = None, touched_files: list[str] | None = None, remote: bool | None = None) -> dict[str, Any]`:
  - Build `merged_files: list[str] = []` starting from `[*matched.files, *matched.contracts]` when `matched is not None`, then appending stripped non-empty entries from `touched_files or []` while deduplicating (`dict.fromkeys`).
  - Pass `target_spec_files=merged_files or None` to `collect_decisions(...)`.
- Update `create_mcp_server(cwd, *, config_path=None, global_env=None, profile: Literal["full", "core"] | None = None)`:
  - Resolve `active_profile = _resolve_mcp_profile(profile, cwd=cwd, global_env=global_env)`.
  - Always register the 3 MCP resources (`spechatch://constitution`, `spechatch://roadmap`, `spechatch://config`).
  - Conditionally register each `@mcp.tool(...)` only when `active_profile == "full"` or the tool's name is in `MCP_CORE_TOOLS` (using a clean local helper `_register_tool(name, annotations)` that either decorates with `mcp.tool(annotations=annotations)` or acts as a no-op decorator when skipped).
  - Add `touched_files: Annotated[list[str] | None, Field(description=...)] = None` to `spechatch_context` and pass it through to `toolset.context(...)`.
- Update `run_mcp_server(..., profile: Literal["full", "core"] | None = None)` to forward `profile` to `create_mcp_server(...)`.

### `src/spechatch/cli.py`
- Add `--profile` (`choices=("full", "core")`, `default=None`) to `mcp_parser` with help text documenting that `full` (19 tools) is the default and `core` exposes the 5 essential lifecycle tools (`SPECHATCH_MCP_PROFILE` fallback).
- Pass `profile=args.profile` in `_cmd_mcp(...)` to `run_mcp_server(...)`.

### Documentation & Manpage
- `.env.example`: Document `# SPECHATCH_MCP_PROFILE=full` (`full` or `core`).
- `README.md`: Document `SPECHATCH_MCP_PROFILE` in the environment variables table and add a brief `--profile core` note in the MCP Server section.
- `src/spechatch/manpage.py` & `docs/cli-reference.md`: Document `--profile` under `spechatch mcp` and regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- **Environment Variable:** `SPECHATCH_MCP_PROFILE` (`"full"` | `"core"`, default `"full"`).
- **CLI Flag:** `spechatch mcp [--profile {full,core}]` (default `None` → env fallback → `"full"`).
- **MCP Tool Parameter (`spechatch_context`):**
  ```python
  touched_files: Annotated[
      list[str] | None,
      Field(
          description=(
              "Optional list of repository-relative file paths the agent is reading or editing "
              "(e.g. ['src/auth/login.py']). Merged with any `spec_id` files/contracts to "
              "annotate `matches_spec_scope` and sort scope-matching active decisions first."
          )
      ),
  ] = None
  ```
- **Dependencies:** Zero new runtime or dev dependencies.

## 3. Test Strategy

- `tests/test_mcp_server.py`:
  - Verify `create_mcp_server(cwd)` defaults to `"full"` with all 19 tools and 3 resources.
  - Verify `create_mcp_server(cwd, profile="core")` registers strictly the 5 `MCP_CORE_TOOLS` and 3 resources.
  - Verify `SPECHATCH_MCP_PROFILE=core` selects the 5-tool profile when `profile=None`, and explicit `profile="full"` overrides it.
  - Verify invalid `profile` raises `MCPServerError`.
  - Verify `spechatch mcp --profile core` / `--profile full` CLI argument parsing and forwarding to `run_mcp_server`.
  - Verify `toolset.context(touched_files=[...])` without `spec_id` sets `matches_spec_scope` and sorts matching active decisions first.
  - Verify `toolset.context(spec_id=..., touched_files=[...])` merges spec files and `touched_files` with deduplication.
  - Verify `toolset.context(touched_files=[])` and whitespace-only entries omit `matches_spec_scope`.
  - Existing JSON Schema description test automatically validates `touched_files` parameter description.
- `tests/test_settings.py`:
  - Verify `SpechatchSettings().mcp_profile == "full"` by default and `SPECHATCH_MCP_PROFILE=core` loads `"core"`.
- `tests/test_readme_docs.py`:
  - Automatically verifies `SPECHATCH_MCP_PROFILE` is documented in `.env.example` and `README.md`.
