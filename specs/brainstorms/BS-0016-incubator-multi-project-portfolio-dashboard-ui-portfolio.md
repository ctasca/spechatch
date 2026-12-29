---
id: BS-0016
kind: brainstorm
title: Incubator Multi-Project Portfolio Dashboard (/ui/portfolio)
status: draft
created: 2026-12-29 10:40
updated: 2026-12-29 10:40
tests:
  required: false
---

# BS-0016 — Incubator Multi-Project Portfolio Dashboard (`/ui/portfolio`)

## 1. Problem

The SpecHatch Incubator server already supports multiple projects under an organization (e.g., `spechatch`, `spechatch-site`, backend/frontend microservices), with per-project RBAC, specs, test health, leases, decisions, lessons, and Live Spec Boards.

However, the Live Spec Board is currently **single-project only** (`/ui/projects/{slug}/board`). Engineering leads, founders, and multi-repo teams cannot see across their repositories in one place:
- Which projects currently have active `in_progress` specs, open leases, or **regressed tests**?
- What is the combined Fibonacci velocity / completion health across all projects in the org?
- Which project currently has a live test run spinning?

Switching between repos requires launching separate `spechatch board` sessions per project.

## 2. Options Considered

1. **Option A — Principal-Scoped Portfolio Dashboard (`/ui/portfolio` + `/api/spechatch/v1/portfolio/data`) (Recommended):**
   - **Auth & RBAC:** Reuse the existing single-use launch-ticket → `HttpOnly; SameSite=Strict` cookie flow (`POST /api/spechatch/v1/portfolio/session` → `/ui/portfolio/redeem?ticket=...`), launched via `spechatch board --portfolio` (or a subtle **All Projects** switcher in the Live Board header when the principal has access to `>= 2` projects).
   - **Strict RBAC isolation:** Only projects where the authenticated principal holds `viewer` (or higher) membership are included in the portfolio payload — never leaking project slugs, counts, or metadata from unauthorized projects.
   - **Dashboard layout (zero-XSS DOM APIs, matching `board.css` dark/light themes):**
     - **Org KPI Strip:** Total projects, total specs, `% done`, active `in_progress`, total **regressed** specs, active leases, active test-run spinners, and combined Fibonacci points.
     - **Project Cards Grid:** One card per accessible project showing project name, `current_version`, completion progress bar, status counts, regressed badge (red pulse if `> 0`), active test-run pill, active leases, and a one-click link to open that project's Live Spec Board.
     - **Cross-Project Attention Feed:** Aggregated list of currently **regressed** specs, **active leases**, and **in-progress** specs across all accessible projects, filterable by project or severity.
   - **Live updates:** Either multiplex SSE across accessible project slugs or lightweight periodic refresh + SSE push on project updates.
   - **Multi-DB Concurrency (`DEC-0001`):** Extend `tests/test_concurrent_mcp_incubator_simulation.py` to test concurrent multi-project portfolio reads + writes across SQLite, PostgreSQL, MySQL, and MariaDB.

2. **Option B — CLI-Only Portfolio Summary (`spechatch status --all`):**
   - Print a terminal table of all accessible Incubator projects without a browser UI.
   - *Trade-off:* Useful as a companion flag, but misses the visual executive/team cockpit that makes the Live Spec Board compelling.

3. **Option C — Public Unauthenticated Org Dashboard:**
   - Serve `/ui/portfolio` without auth when Incubator is running.
   - *Rejected:* Violates SpecHatch's strict auth-by-default and project-scoped RBAC security model.

## 3. Recommendation

Pursue **Option A** (optionally paired with a lightweight `spechatch board --portfolio` CLI flag):
- Gives multi-repo teams and solo founders managing paired repos (like `spechatch` + `spechatch-site`) a single live command center with zero new runtime dependencies and strict zero-XSS CSP headers.
- Reuses existing `Project`, `SpecLedgerRow`, `ActiveTestRunRegistry`, and `BoardSession` primitives.

## 4. Open Questions

- Should a portfolio cookie (`spechatch_portfolio_session`) also authorize drill-down into `/ui/projects/{slug}/board` for any project the principal has `viewer`+ access to (avoiding re-running `spechatch board` per repo), or should drill-down mint a short-lived project board session server-side?
- Should `/ui/portfolio` support live SSE streaming across all accessible projects (reusing `EventBroadcaster`), or poll `/api/spechatch/v1/portfolio/data` every 15s?
- Should `BoardSession` be extended with a nullable `project_id` (`NULL` = portfolio scope, checked against principal's current project memberships on every request) via an Alembic migration, or use a separate `PortfolioSession` table?
- Should the portfolio view also display an optional **Org-Wide Lessons Learned** summary (especially `org_wide: true` lessons)?
