# 000064 — Technical Plan

## 1. Architecture & Modules

1. **`docs/universal-agent-compiler.md`** *(new documentation guide)*
   - Structured in 8 clear sections with a Mermaid architecture diagram, canonical YAML examples, complete 9-IDE compilation matrix, committed vs. local-compile (`gitignore_targets: true`) comparison, brownfield `spechatch agents import` walkthrough (embedding `images/agents-import-dry-run.png`), Incubator Org Pack Registry (`push` / `pull` / `registry`) workflow, and Layer 1 security gate + troubleshooting reference.
2. **`README.md` & `docs/ai-agents-and-mcp.md`**
   - Add `docs/universal-agent-compiler.md` row to the `Documentation Guides` table in `README.md` (using the PyPI-safe GitHub blob URL).
   - Add a prominent link to `./universal-agent-compiler.md` in Section 6 of `docs/ai-agents-and-mcp.md`.
3. **`tests/test_readme_docs.py`**
   - Add `"docs/universal-agent-compiler.md"` to `expected_guides` in `test_docs_guides_and_images_integrity()`.
   - Add `test_universal_agent_compiler_guide_covers_all_adapters_and_config_fields()` asserting every key of `ADAPTER_REGISTRY` and every field of `AgentCompilerConfig` appears in `docs/universal-agent-compiler.md`.

## 2. Data Contracts & Dependencies

- Pure documentation + pytest drift guard; no runtime dependencies or schema changes.

## 3. Test Strategy

- `tests/test_readme_docs.py` verifies guide existence, `README.md` PyPI-safe link, image integrity, and 100% adapter/config field coverage.
