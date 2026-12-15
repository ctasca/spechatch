# 000094 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/mcp_server.py`**:
  - Keep all existing `SpechatchMCPToolset` methods intact (`context`, `list_specs`, `new_spec`, `step`, `verify`, `roadmap_sync`, `claim`, `revise`, `epic_status`, `epic_next`, `healthcheck`, `test_run`, `promote`, `doctor`, `version`, `clarify`, `security_audit`, `security_scan`, `inspect`) so internal Python callers remain unaffected.
  - Consolidate the `@_tool(...)` registrations in `create_mcp_server()` from **19 → 11 tools**:
    - `spechatch_context`: add `list_only: bool = False`, `kind: str | None = None`, `status: str | None = None` to absorb `list_specs`.
    - `spechatch_verify`: add `mode: Literal["verify", "inspect", "all"] = "verify"` plus optional `spec_id`, `kind`, `active_only`, `strict`, `locale` to absorb `inspect`.
    - `spechatch_spec_lifecycle`: new consolidated mutating tool with `action: Literal["step", "claim", "release", "revise", "promote"]` dispatching to `step`, `claim(action="claim"|"release")`, `revise`, and `promote`.
    - `spechatch_epic`: new consolidated read-only tool with `action: Literal["status", "next"] = "status"` dispatching to `epic_status` / `epic_next`.
    - `spechatch_doctor`: add `remote_only: bool = False` to absorb `healthcheck`.
    - `spechatch_security`: new consolidated read-only tool with `mode: Literal["audit", "scan", "all"] = "audit"` dispatching to `security_audit` / `security_scan`.
    - Keep `spechatch_new_spec`, `spechatch_clarify`, `spechatch_roadmap_sync`, `spechatch_test_run`, and `spechatch_version` as standalone tools.
  - Tighten all 11 tool docstrings to `[120, 240]` chars and all `Field(description=...)` strings to concise phrases (`>= 20` chars).
- **`src/spechatch/agents.py` & `src/spechatch/locales/*.json` & `.agents/skills/spechatch-driven-development/SKILL.md`**:
  - Update references to old tool names (e.g. `spechatch_inspect` → `spechatch_verify(mode="inspect")`, `spechatch_step` → `spechatch_spec_lifecycle(action="step")`) across `agents.py` and all 5 locale files (`en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`), then run `spechatch agents sync`.
- **Documentation (`README.md`, `docs/ai-agents-and-mcp.md`, `docs/project-config-reference.md`, `docs/step-by-step-guide.md`)**:
  - Update tool count (`19` → `11`) and consolidated tool table/examples.

## 2. Data Contracts & Dependencies

- **MCP Tool Surface (`full` = 11 tools, `core` = 5 tools, 3 resources):**
  - `MCP_CORE_TOOLS` remains `{"spechatch_context", "spechatch_new_spec", "spechatch_clarify", "spechatch_verify", "spechatch_roadmap_sync"}`.
  - All 11 tools declare all 4 boolean `ToolAnnotations`.
- **Dependencies:** None added or changed.

## 3. Test Strategy

- **`tests/test_mcp_server.py`**:
  - Update tool-count and annotation assertions from `19` → `11`.
  - Update tool-invocation tests for consolidated tools (`spechatch_context(list_only=True)`, `spechatch_verify(mode="inspect"|"all")`, `spechatch_spec_lifecycle`, `spechatch_epic`, `spechatch_doctor(remote_only=True)`, `spechatch_security`).
  - Keep `HF-0009` lower-bound richness test (`>= 120` chars tool desc, `>= 20` chars param desc) for all 11 tools.
  - Add `test_mcp_schema_token_budget_stays_compact` enforcing `<= 240` chars per tool docstring, `full <= 14,500` chars, and `core <= 6,500` chars.
- **`tests/test_inspect.py`, `tests/test_security_audit.py`, `tests/test_agent_catalog.py`**:
  - Update MCP tool-name references (`spechatch_verify`, `spechatch_security`, skill text assertions).
- **Quality Gate:** Run `make test`, `uv run spechatch doctor --tokens --skip-remote`, `spechatch_verify`, and `make check` (after user confirmation).
