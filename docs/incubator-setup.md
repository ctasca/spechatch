# Multi-Project Incubator Server Setup Guide

The **Incubator** is an optional, stateless FastAPI + SQLModel + Alembic server that coordinates multiple developers, repositories, and AI agents around one authoritative database (**Neon PostgreSQL**, **MySQL 8+ / MariaDB 10.6+**, or **SQLite**).

> **Other guides:** [Cloud Deployment Guide (Cloud Run / Cloudflare / Fly.io)](./cloud-deployment-guide.md) · [Complete Step-by-Step Guide](./step-by-step-guide.md) · [Methodology & Philosophy](./methodology-and-philosophy.md) · [Getting Started](./getting-started.md) · [AI Agents & Native MCP](./ai-agents-and-mcp.md) · [Webhooks & Notifications](./webhooks-and-notifications.md) · [CLI Reference](./cli-reference.md)

---

## 1. Choose & Configure Your Database (Server / Operator Only)

> **Security Note — Server & Superuser Operator Secret Only:** `SPECHATCH_DATABASE_URL` is a **server-side secret** of the Incubator service itself (configured in your hosting platform's secret manager or container runtime environment). Only the **Incubator operator / superuser** needs temporary local access to `SPECHATCH_DATABASE_URL` when running one-time DB-direct bootstrap (`spechatch admin init`) or break-glass recovery commands (`spechatch admin ...`). **Regular developers and AI agents should NEVER set `SPECHATCH_DATABASE_URL`** — they only store `SPECHATCH_URL` and their personal `SPECHATCH_API_KEY` (`shk_*`) and communicate with the Incubator strictly over HTTPS.

`spechatch` normalizes database URLs automatically (`postgres://` / `postgresql://` → `postgresql+psycopg://`; `mysql://` / `mariadb://` → `mysql+pymysql://` with the `[mysql]` extra) and namespaces every table with `SPECHATCH_TABLE_PREFIX` (default `spechatch_`).

```bash
# On the Incubator server (or operator machine for one-time `spechatch admin init` only):
# Store in your server secret manager, or locally in ~/.config/spechatch/.env (0600 permissions)
spechatch secret put DATABASE_URL --shared

# Verify DB connectivity (and wake scale-to-zero Neon instances)
spechatch ping --db
```

On first startup, Alembic automatically runs all bundled migrations (`0001`–`0008`), creating the 15 `spechatch_*` tables:

![The 15 spechatch_* tables created automatically in Neon PostgreSQL](images/incubator-db-tables.png)

---

## 2. Bootstrap Your First Superuser (Production / Authenticated Mode)

For shared team deployments, always enable authentication (`SPECHATCH_AUTH_ENABLED=true`). Run the one-time DB-direct bootstrap command to create the initial `superuser` and mint your first `shk_*` human API key:

```bash
spechatch admin init --username admin --full-name "Platform Admin"
```

Store the one-time printed `shk_*` key and server URL locally:

```bash
spechatch secret put URL https://incubator.example.com --shared
spechatch secret put API_KEY --shared
```

> **Break-glass recovery:** If a superuser loses their key or leaves the team, DB-direct operators can run `spechatch admin reset-password <user> --rotate-key` or `spechatch admin transfer-superuser --from <old> --to <new>`.

---

## 3. Run the Server (Local Process or Docker)

### Option A — Local Process (`spechatch serve`)

```bash
# Local authenticated server (127.0.0.1:8787; SPECHATCH_AUTH_ENABLED=true by default)
spechatch serve

# Production bind (auth enforced by default)
spechatch serve --host 0.0.0.0 --port 8787

# Optional solo local open mode (explicit opt-out, local dev only)
spechatch serve --allow-insecure-open-mode
```

### Option B — Stateless Docker Container (`spechatch incubator init`)

In any directory or deployment repo, scaffold a ready-to-build PyPI-based `Dockerfile` (non-root `USER spechatch`, `[incubator,mysql]` drivers, `/api/spechatch/v1/health` `HEALTHCHECK`) and `.dockerignore`:

```bash
spechatch incubator init

# Build locally
docker build --load -t spechatch-incubator .

# Run using your stored ~/.config/spechatch/.env (or explicit -e flags)
docker run --rm -p 8787:8787 \
  --env-file ~/.config/spechatch/.env \
  -e SPECHATCH_AUTH_ENABLED=true \
  spechatch-incubator
```

Verify the running server:

```bash
spechatch healthcheck
```

---

## 4. Manage Projects, Users, Roles & API Keys from the CLI

Everything can be administered directly through `spechatch incubator` (all subcommands support `--json`, and accept either a `usr_*` ID or username):

```bash
# 1. Create a project (superuser only)
spechatch incubator project create my-app --name "My App" --description "Core platform"

# 2. Create a teammate account (superuser only; prompts for password securely)
spechatch incubator user create alice --full-name "Alice Dev" --role member

# 3. Assign project role (owner | maintainer | developer | viewer)
spechatch incubator member add my-app alice --role developer

# 4. Mint a personal API key (actor_type: human | agent | ci)
spechatch incubator key create alice --name alice-laptop --actor-type human
spechatch incubator key create alice --name alice-agent --actor-type agent
```

On her workstation, Alice **only** configures the Incubator URL and her personal API key (never `DATABASE_URL`):

```bash
spechatch secret put URL https://incubator.example.com
spechatch secret put API_KEY   # paste shk_... when prompted
```

### Day-2 Administration

```bash
# List & inspect
spechatch incubator user list
spechatch incubator project list
spechatch incubator project show my-app
spechatch incubator member list my-app
spechatch incubator key list alice

# Update, deactivate, or reactivate users & projects (last active superuser is protected with 409)
spechatch incubator user update alice --role superuser
spechatch incubator user deactivate bob
spechatch incubator project deactivate legacy-app
spechatch incubator project activate legacy-app

# Revoke a compromised key or inspect the immutable audit trail
spechatch incubator key revoke key_01abc...
spechatch incubator audit --limit 50
```

### RBAC Quick Reference

| Action | Allowed Roles |
| :--- | :--- |
| Create / list / update / deactivate users, view `/audit` | `superuser` only |
| Create projects | `superuser` only |
| Update / deactivate / reactivate a project, update project settings | Project `owner` or `superuser` |
| Add / remove project members, bootstrap project, manage webhooks | Project `maintainer+` or `superuser` |
| Allocate IDs, upsert roadmap, claim/revise specs, ingest tests, bump version | Project `developer+` or `superuser` |
| Approve human checkpoints (`spechatch approve`) | Project `maintainer+` **with `actor_type=human` key** |
| Read roadmap, context, epics, health, version | Project `viewer+` or `superuser` |

---

## 5. Bootstrap Existing Specs & Sync Test Health

Inside your repository (with `spechatch.project.yml` configured):

```bash
# Seed monotonic counters (highest + 1) and import existing specs into the ledger
spechatch bootstrap

# Run configured test runners and ingest per-spec health into the Incubator
spechatch test run --remote

# Atomically bump the project's version on the Incubator + local manifests
spechatch version bump minor --remote
```

Every spec's `status`, `version`, `owner`, `content_hash`, and `health` (`healthy` / `regressed`) is tracked live in `spechatch_spec_ledger`:

![Live spechatch_spec_ledger rows in Neon PostgreSQL](images/incubator-spec-ledger.png)

And running `spechatch test run --remote` attributes JUnit results directly to each spec while streaming `200 OK` updates to the Incubator:

![Split terminal showing spechatch test run --remote alongside live FastAPI Incubator logs](images/incubator-test-ingest.png)

---

## 6. Incubator HTTP & SSE API Reference

All endpoints live under `/api/spechatch/v1` (interactive Swagger UI available at `/docs`).

| Group | Method & Path | Min Role | Purpose |
| :--- | :--- | :--- | :--- |
| **Health** | `GET /health` | Public | Live `SELECT 1` DB healthcheck (`200 ok` / `503 degraded`), `db_latency_ms`, `auth_enabled`, and `version`. |
| **Auth & Users** | `GET /auth/me` | Authenticated | Inspect active principal, scopes, and memberships. |
| | `POST /users`, `GET /users`, `PATCH /users/{id}` | `superuser` | Create, list, update, or deactivate users (Argon2id hashing; blocks demoting/deactivating last active superuser). |
| | `POST /users/{id}/api-keys`, `GET /users/{id}/api-keys`, `DELETE /api-keys/{id}` | `superuser` / self | Issue (one-time plaintext), list, and revoke `shk_*` API keys. |
| | `GET /audit` | `superuser` | Query immutable `auth_audit_events` log. |
| **Projects** | `POST /projects`, `GET /projects`, `GET /projects/{slug}`, `PATCH /projects/{slug}` | `superuser` / `viewer+` / `owner` | Create, list, inspect, update, or archive/reactivate projects. |
| | `POST /projects/{slug}/members`, `GET /projects/{slug}/members`, `DELETE /projects/{slug}/members/{user_id}` | `maintainer+` | Manage project memberships & roles. |
| | `GET /projects/{slug}/settings`, `PATCH /projects/{slug}/settings` | `viewer+` / `owner` | Read or update DB-authoritative project governance settings (enforcement mode, human approvals, lease TTL caps, constitution hash). |
| | `GET /projects/{slug}/version`, `POST /projects/{slug}/version/bump` | `viewer+` / `developer+` | Read or atomically bump monotonic SemVer/CalVer project version (`FOR UPDATE`, `Idempotency-Key`, dispatches `version.bumped` webhooks). |
| **Ledger** | `POST /projects/{slug}/ids` | `developer+` | Atomic monotonic ID allocation (requires `Idempotency-Key` header). |
| | `POST /projects/{slug}/roadmap`, `POST /projects/{slug}/roadmap/bulk`, `GET /projects/{slug}/roadmap` | `developer+` / `viewer+` | Upsert (single or bulk with DAG cycle detection and atomic `spec_links` reconciliation) or list live roadmap rows (including `closed_reason`). |
| **Spec Links** | `POST /projects/{slug}/specs/{id}/links`, `GET .../specs/{id}/links`, `DELETE .../specs/{id}/links/{link_id}` | `developer+` / `viewer+` | Idempotently upsert, list, or delete normalized external tracker/PR/Project/doc links for a spec (validates safe `http(s)` URLs). |
| | `GET /projects/{slug}/links`, `POST /projects/{slug}/links/query` | `viewer+` | List all project links or run cross-branch reverse lookup via JSON body (`ref`, `provider`, `kind`, `spec_id`, `url`) with zero query parameters. |
| | `POST /projects/{slug}/specs/{id}/tests` | `developer+` | Record a spec test run bound to `content_hash`. |
| | `POST /projects/{slug}/specs/{id}/abandon` | `developer+` | Mark a spec `abandoned` without ever reusing its ID. |
| | `POST /projects/{slug}/bootstrap` | `maintainer+` | Idempotently seed counters & ledger rows from an existing repo. |
| **Coordination** | `POST /projects/{slug}/specs/{id}/approvals`, `GET .../approvals` | `maintainer+` (`human`) / `viewer+` | Record/list human checkpoint approvals bound to `content_hash` & `constitution_hash`. |
| | `POST /projects/{slug}/specs/{id}/revise`, `GET .../revisions` | `developer+` / `viewer+` | Increment `rev`, record Change Delta, reopen `done` spec. |
| | `POST /projects/{slug}/specs/{id}/claim`, `DELETE .../claim` | `developer+` | Acquire/renew (`409` on active foreign lease) or release soft TTL lease. |
| | `GET /projects/{slug}/epics/{id}`, `GET .../epics/{id}/next` | `viewer+` | Dynamic epic progress roll-up & unblocked, unleased child queue. |
| | `GET /projects/{slug}/context?spec_id=...` | `viewer+` | Agent orientation context (active specs, leases, regressed specs, active decisions, epic/upstream deps). |
| | `GET /projects/{slug}/events` | `viewer+` | Typed Server-Sent Events (`text/event-stream`; accepts Bearer API key or project-scoped board cookie). |
| **Live Spec Board** | `POST /projects/{slug}/board/session`, `GET /ui/projects/{slug}/board/redeem`, `GET /ui/projects/{slug}/board`, `GET /projects/{slug}/board/data`, `POST /projects/{slug}/board/logout` | `viewer+` / Cookie | CLI-launched (`spechatch board`) interactive Kanban Board & Dependency Graph with single-use `30s` tickets, project-scoped `HttpOnly` cookies, strict zero-`unsafe-inline` CSP, and live SSE auto-updates. |
| **CI & Webhooks** | `POST /projects/{slug}/tests/ingest` | `developer+` | Ingest JUnit attribution results, update live `health`, emit `spec.regressed` / `spec.recovered` (with optional batch digest). |
| | `POST /projects/{slug}/webhooks`, `GET .../webhooks`, `PATCH .../webhooks/{id}`, `POST .../webhooks/{id}/test`, `GET .../webhooks/{id}/deliveries`, `DELETE .../webhooks/{id}` | `maintainer+` / `viewer+` | Register (`json`/`slack`/`discord`/`teams`), list (masked), toggle, ping-test, inspect delivery logs, and delete filtered HMAC-SHA256 webhooks. |

---

## 7. Live Interactive Spec Board & Dependency Graph (`spechatch board`)

Launch the real-time browser Spec Board directly from your terminal — authenticated via a single-use `30s` launch ticket exchanged for a project-scoped `HttpOnly` session cookie (or `--local` for an offline loopback preview with automatic stat-fingerprint live refresh):

```bash
# Open the Live Spec Board backed by your Incubator (SSE real-time updates)
spechatch board

# Open directly in the interactive Dependency Graph view
spechatch board --view graph

# Run offline against local specs/ on 127.0.0.1 with automatic live refresh
spechatch board --local
```

- **Kanban Board & Slide-Out Inspector:** Track specs across workflow columns with collapsible `Done`, `Deferred`, and `Wont Fix` columns, `ID ↓` / `ID ↑` Spec ID sorting on `Done`, live KPIs, and a slide-out detail drawer showing task progress, test health, owner, leases, and clickable dependencies:

![Live Spec Board showing workflow columns, expanded Done column, and slide-out Spec Inspector drawer](images/live-spec-board-drawer.png)

- **Compact Collapsed Columns:** Keep active workflow columns front and center by collapsing `Done`, `Deferred`, and `Wont Fix` into vertical count strips (one click to expand):

![Live Spec Board with the Done column collapsed into a vertical strip](images/live-spec-board-collapsed.png)

- **Interactive Dependency Graph & Lineage Highlighting:** Pan, zoom, and hover over any epic or spec node to highlight its upstream/downstream dependency lineage across the entire repository:

![Interactive Dependency Graph highlighting E-0004 epic lineage and child specs](images/live-spec-graph-lineage.png)

- **Focused Epic & Kind Filtering:** Filter the board or dependency graph by search query, epic ID, spec kind, regressed status, or active lease:

![Dependency Graph filtered to epic E-0005 showing its layered child spec DAG](images/live-spec-graph-epic.png)

---

## Next Steps

- **[Webhooks & Notifications](./webhooks-and-notifications.md)** — Receive rich Slack, Discord, or Microsoft Teams cards whenever specs transition, regress, or bump versions.
- **[AI Agents & Native MCP](./ai-agents-and-mcp.md)** — Enable `SPECHATCH_INCUBATOR_AUTO_SYNC=true` so AI agents sync seamlessly with your Incubator.
