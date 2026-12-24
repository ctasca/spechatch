---
id: DEC-0001
status: active
choice: Require multi-developer concurrency simulation coverage for all Incubator,
  MCP, and Live Board features
rejected:
- Rely on single-client unit tests alone
- Test multi-developer concurrency only on SQLite
reason: Single-user unit tests miss race conditions, MySQL REPEATABLE READ stale reads,
  IntegrityError upsert collisions, and post-commit SSE ordering bugs across SQLite,
  PostgreSQL, MySQL, and MariaDB. Extending tests/test_concurrent_mcp_incubator_simulation.py
  guarantees every new feature is stress-tested across all 4 databases in CI.
scope:
- src/spechatch/incubator/**
- src/spechatch/mcp_server.py
- tests/test_concurrent_mcp_incubator_simulation.py
specs:
- '000127'
- '000134'
- '000135'
- '000136'
- '000137'
version: 0.125.0
created: 2026-12-24 10:39
updated: 2026-12-24 10:39
---

# DEC-0001 — Require multi-developer concurrency simulation coverage for all Incubator, MCP, and Live Board features

## 1. Context & Rationale

Single-user unit tests miss race conditions, MySQL REPEATABLE READ stale reads, IntegrityError upsert collisions, and post-commit SSE ordering bugs across SQLite, PostgreSQL, MySQL, and MariaDB. Extending tests/test_concurrent_mcp_incubator_simulation.py guarantees every new feature is stress-tested across all 4 databases in CI.

## 2. Rejected Alternatives

- Rely on single-client unit tests alone
- Test multi-developer concurrency only on SQLite

## 3. Consequences & Scope

- **Governed Paths:** `src/spechatch/incubator/**`, `src/spechatch/mcp_server.py`, `tests/test_concurrent_mcp_incubator_simulation.py`
- **Affected Specs:** `000127`, `000134`, `000135`, `000136`, `000137`
