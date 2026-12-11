# Plan — 000074: Incubator Decision Ledger, Atomic Counters, Auto-Sync & Webhooks

## Architecture & Module Changes

1. **`src/spechatch/incubator/models.py` & `0010_decisions_ledger.py`**:
   - Add `DecisionLedgerRow` SQLModel (`<prefix>decisions`, unique `(project_id, decision_id)`).
   - Add forward & reversible Alembic migration `0010_decisions_ledger.py` (using `_t("decisions")` / `_t("projects")` table-prefix helper, dialect-safe for SQLite, Postgres, MySQL).
2. **`src/spechatch/incubator/notifier.py`**:
   - Add `decision.created`, `decision.superseded`, `decision.deprecated` event support & Slack/Discord/Teams/JSON formatters.
3. **`src/spechatch/incubator/routes_ledger.py` & `routes_coordination.py`**:
   - Add `POST /decisions/allocate` (reusing `SpecCounter` with `counter_name="decision"`), `POST /decisions/sync` (state-transition-only webhook dispatch + counter floor sync), and `GET /decisions`.
   - Enrich `GET /context` in `routes_coordination.py` with `active_decisions`.
4. **`src/spechatch/client.py`**:
   - Add `allocate_decision_id(...)`, `sync_decisions(...)`, and `list_decisions(...)` methods on `IncubatorClient`.
5. **`src/spechatch/cli.py` & `src/spechatch/mcp_server.py`**:
   - Add `--remote` / `--local` flags to `spechatch decisions add|supersede|deprecate` and wire auto-sync + graceful offline fallback.
   - Piggyback `sync_decisions(...)` onto `spechatch sync` and `spechatch roadmap sync` (skipped on `--local` / `--dry-run`).
   - Merge remote `active_decisions` in `SpechatchMCPToolset.context()` (0 new MCP tools).
6. **`tests/test_incubator_decisions.py`**:
   - Cover atomic allocation, idempotency, state-transition-only webhooks, CLI auto-sync / `--local` / `--dry-run` / offline fallback, `spechatch_context` remote merge, and `0010` Alembic upgrade/downgrade.
