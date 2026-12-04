# 000055 — Architectural Plan

## 1. Architecture & Modules

- **`src/spechatch/inspect_specs.py`**: Core template conformance engine (`InspectFinding`, `SpecInspectResult`, `InspectReport`, `InspectError`, `inspect_specs()`). Resolves expected artifacts via `render_spec_artifacts(config, cwd, dummy_ctx, locale=effective_locale)` and checks missing sibling artifacts, required frontmatter keys, normalized H2 headings (stripping optional numeric prefixes and trailing parenthetical hints like `(EARS)`), and leftover template boilerplate.
- **`src/spechatch/cli.py`, `completion.py`, `manpage.py`**: Wires `spechatch inspect [spec_id] [--kind ...] [--active-only] [--strict] [--lang ...] [--json]` into `LOCAL_COMMANDS`, `_SPEC_ID_COMMANDS`, and `COMMAND_DOCS["inspect"]`.
- **`src/spechatch/mcp_server.py`**: Exposes `SpechatchMCPToolset.inspect()` as the 19th native MCP tool `spechatch_inspect`.

## 2. Data Contracts & Dependencies

- Zero new external dependencies; reuses Pydantic v2 models, PyYAML, `discover_specs()`, and `render_spec_artifacts()`.
- Terminal statuses for `--active-only` are determined from `config.statuses.definitions[status].category in ("complete", "closed")`.

## 3. Test Strategy

- `tests/test_inspect.py`: Unit & CLI tests covering missing H2 sections, missing sibling artifacts (`plan.md`), custom `.spechatch/templates/` overrides, numbered vs unnumbered H2 normalization, `--active-only`, `--strict` placeholder promotion, unknown spec errors, and `SpechatchMCPToolset.inspect()`.
- `tests/test_mcp_server.py`: Verifies `toolset.inspect()` integration alongside existing MCP tools.
