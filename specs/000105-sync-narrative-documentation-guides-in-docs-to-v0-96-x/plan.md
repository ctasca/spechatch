# 000105 — Technical Plan

## 1. Architecture & Modules

### 1.1 `docs/webhooks-and-notifications.md`
- Update the supported event catalog to include `decision.*` (`decision.created`, `decision.superseded`, `decision.deprecated`) and `roadmap.summarized`.
- Add a concise section on **Batched Test Regression & Recovery Digests** (`SPECHATCH_WEBHOOK_BATCH_THRESHOLD`).
- Add a dedicated section on **Roadmap Summary Webhooks (`roadmap.summarized`)** covering:
  - Incubator fan-out (`spechatch roadmap summarize --since 7d --audience stakeholders --notify`)
  - Single-webhook targeting (`--webhook <id>`, bypassing `*` fan-out)
  - Standalone Git-only delivery (`--webhook-url`, `--webhook-format teams|slack|discord|json`, `--webhook-secret`)
  - Ordering and card layout (`--sort newest|oldest`, `--mode chronological|grouped`).

### 1.2 `docs/getting-started.md`
- Add `spechatch doctor --tokens --skip-remote` under Section 6 (Audit Your Workspace & Token Footprint).
- Add concise sections for **Explain What Shipped (`spechatch understand`)** and **Deterministic Docs Q&A (`spechatch ask`)**.
- Mention Setup Wizard's optional Makefile/justfile `--append` flow.
- Update the footer link to `36-pack catalog` and `11-tool native MCP server`.

### 1.3 `docs/ai-agents-and-mcp.md`
- Update catalog counts to **36 bundled packs** (17 skills + 19 rule packs).
- List all 7 core skills (`spechatch-driven-development`, `spechatch-context`, `spechatch-sync-cursor`, `spechatch-understand`, `spechatch-roadmap-summarize`, `spechatch-decisions`, `spechatch-ask`) and optional `spechatch-hatch`.
- Align the MCP Tools section with the `full` (11 tools, all 11 work locally) vs `core` (5 tools) profiles and `touched_files` decision prioritization.

### 1.4 `docs/methodology-and-philosophy.md`
- Update the closing link from `29-pack catalog` / `15-tool MCP server` to `36-pack catalog` / `11-tool MCP server`.

### 1.5 `tests/test_readme_docs.py`
- Add `test_narrative_docs_freshness_v096()` asserting no stale `29-pack`, `31 bundled packs`, or `15-tool` strings across `docs/*.md`, and verifying `roadmap.summarized`, `--webhook`, and `--webhook-url` appear in `docs/webhooks-and-notifications.md`.

## 2. Data Contracts & Dependencies

- Documentation and test changes only; zero runtime dependencies or API changes.

## 3. Test Strategy

- Run `make lint`, `make typecheck`, and `make test` (including `tests/test_readme_docs.py`).
- Run `spechatch_verify(mode="all", spec_id="000105")`.
