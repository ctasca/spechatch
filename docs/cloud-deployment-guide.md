# Deploying the Incubator to the Cloud (Docker + Cloud Run, Cloudflare Containers & Fly.io)

This guide walks you step-by-step through deploying `spechatch`'s stateless **FastAPI + SQLModel Incubator** container to managed cloud platforms backed by **Neon PostgreSQL** (or MySQL/MariaDB), so your team and AI agents never have to run `spechatch serve` locally.

> **Other guides:** [Incubator Server Setup](./incubator-setup.md) · [Complete Step-by-Step Guide](./step-by-step-guide.md) · [Webhooks & Notifications](./webhooks-and-notifications.md) · [CLI Reference](./cli-reference.md)

---

## Architecture Overview

Because the Incubator is **100% stateless** (all ledger rows, atomic ID counters, leases, approvals, test runs, webhooks, and org agent packs live in your managed database), it runs cleanly on scale-to-zero serverless container platforms:

```mermaid
flowchart LR
    DEV["Developer CLI & IDE MCP\n(SPECHATCH_URL + shk_* API key)"] -->|"HTTPS + Bearer shk_*"| CR["Managed Container\n(Cloud Run / Cloudflare / Fly.io)\nspechatch serve --host 0.0.0.0 --port 8787\nSPECHATCH_AUTH_ENABLED=true"]
    CI["GitHub Actions / GitLab CI\n(ci API key)"] -->|"HTTPS + Bearer shk_*"| CR
    SM["Secret Manager\n(SPECHATCH_DATABASE_URL)"] -.->|"Runtime secret injection"| CR
    CR -->|"TLS / psycopg"| DB["Neon PostgreSQL\n(or MySQL / MariaDB)"]
```

**Security boundary:**
- Only the **container runtime** (via Secret Manager) and the **superuser operator** (during one-time `spechatch admin init`) ever hold `SPECHATCH_DATABASE_URL`.
- Regular developers, AI agents, and CI pipelines only store `SPECHATCH_URL` and their personal scoped `shk_*` API key.

---

## Prerequisites (One-Time Database Bootstrap)

Before deploying the container, make sure you have:

1. A managed database URL — e.g. a free **Neon PostgreSQL** connection string (`postgresql://USER:PASS@HOST/DB?sslmode=require`).
2. An initial `superuser` and human `shk_*` API key bootstrapped once from your operator terminal (skip if already initialized):

```bash
# Operator machine only — runs Alembic migrations and creates the initial superuser
SPECHATCH_DATABASE_URL="postgresql://USER:PASS@HOST/DB?sslmode=require" \
  spechatch admin init --username admin --full-name "Platform Admin"

# Store your personal one-time shk_* API key locally (chmod 0600)
spechatch secret put API_KEY --shared
```

---

## Primary Recipe: Google Cloud Run + Neon PostgreSQL

**Why Cloud Run:** True scale-to-zero (free tier easily covers personal and small-team Incubator traffic), automatic HTTPS + custom domains, Google Secret Manager integration, and direct `Dockerfile` deployment via Cloud Build (`--source .`) with zero local Docker push required.

### Step 1 — Install & Configure `gcloud`

```bash
# macOS (Homebrew); see https://cloud.google.com/sdk/docs/install for Linux/Windows
brew install --cask google-cloud-sdk

# Sign in to Google Cloud
gcloud auth login

# Create a project (GCP project IDs allow lowercase letters, digits, and hyphens — no dots)
gcloud projects create spechatch-incubator --name="SpecHatch Incubator"
gcloud config set project spechatch-incubator
```

### Step 2 — Link a Billing Account & Enable Required APIs

Cloud Run requires a billing account linked to the project even when your usage stays within the free tier:

```bash
# 1. List available billing accounts
gcloud billing accounts list

# 2. Link your billing account (replace with your ACCOUNT_ID)
gcloud billing projects link "$(gcloud config get-value project)" \
  --billing-account=<YOUR_BILLING_ACCOUNT_ID>

# 3. Enable Cloud Run, Cloud Build, Secret Manager, and Artifact Registry APIs
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com
```

### Step 3 — Scaffold the Production `Dockerfile`

In a dedicated deployment folder, generate `spechatch`'s non-root PyPI-based `Dockerfile` and `.dockerignore`:

```bash
mkdir -p ~/spechatch-incubator-deploy && cd ~/spechatch-incubator-deploy

# Uses latest PyPI release (or pass --version 0.63.0 to pin explicitly)
spechatch incubator init
```

This creates:
- `Dockerfile` — non-root `USER spechatch`, `python:3.11-slim`, `spechatch[incubator,mysql]`, `/api/spechatch/v1/health` `HEALTHCHECK`, listening on `0.0.0.0:8787`.
- `.dockerignore` — excludes `.env`, `.git`, `.spechatch`, and local SQLite files.

### Step 4 — Store `SPECHATCH_DATABASE_URL` in Google Secret Manager

```bash
# Create the secret from stdin (avoids leaking credentials into shell history)
printf '%s' 'postgresql://USER:PASS@HOST/DB?sslmode=require' | \
  gcloud secrets create spechatch-database-url --data-file=-

# Grant Cloud Run's default compute service account read access to the secret
PROJECT_NUMBER=$(gcloud projects describe "$(gcloud config get-value project)" --format='value(projectNumber)')
gcloud secrets add-iam-policy-binding spechatch-database-url \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

> **Quick-test alternative:** For a short-lived throwaway test, you can skip Secret Manager and pass `--set-env-vars "SPECHATCH_AUTH_ENABLED=true,SPECHATCH_DATABASE_URL=postgresql://..."` directly to `gcloud run deploy`. Always use Secret Manager for shared or long-lived deployments.

### Step 5 — Deploy to Cloud Run

Pick a region close to your Neon database (for example, `europe-west1` for EU Neon or `us-central1` for US Neon) to minimize DB round-trip latency:

```bash
gcloud run deploy spechatch-incubator \
  --source . \
  --region europe-west1 \
  --port 8787 \
  --memory 512Mi \
  --min-instances 0 \
  --max-instances 3 \
  --concurrency 40 \
  --cpu-boost \
  --allow-unauthenticated \
  --set-env-vars "SPECHATCH_AUTH_ENABLED=true" \
  --set-secrets "SPECHATCH_DATABASE_URL=spechatch-database-url:latest"
```

**Why these flags:**
- `--port 8787` — matches `CMD ["spechatch", "serve", "--host", "0.0.0.0", "--port", "8787"]` in the generated `Dockerfile`.
- `--min-instances 0 --max-instances 3` — scales to zero when idle and caps burst spend.
- `--cpu-boost` — free Startup CPU Boost that cuts FastAPI + Alembic cold-start time.
- `--allow-unauthenticated` — allows HTTPS requests through Cloud Run's edge so **SpecHatch's own Bearer `shk_*` + RBAC** (`SPECHATCH_AUTH_ENABLED=true`) authenticates every API call cleanly from CLI, MCP, and CI.

![Deploying spechatch-incubator to Google Cloud Run and verifying with spechatch healthcheck](images/cloud-run-deploy-healthcheck.png)

### Step 6 — Verify & Switch Your CLI + MCP Server Over Permanently

Test the live HTTPS `Service URL` printed by `gcloud run deploy`:

```bash
# 1. Verify HTTP + Neon DB health and auth mode
SPECHATCH_URL="https://spechatch-incubator-<PROJECT_NUM>.europe-west1.run.app" \
  spechatch healthcheck

# 2. Verify authenticated API access using your stored shk_* key
SPECHATCH_URL="https://spechatch-incubator-<PROJECT_NUM>.europe-west1.run.app" \
  spechatch incubator project list

# 3. Save the Cloud Run URL permanently (shared across all your repos & IDE MCP servers)
spechatch secret put URL https://spechatch-incubator-<PROJECT_NUM>.europe-west1.run.app --shared

# 4. Confirm JSON healthcheck against the saved URL
spechatch ping --json
```

![Live JSON healthcheck output from Cloud Run Incubator via spechatch ping --json](images/cloud-run-ping-json.png)

> **No more local `spechatch serve`:** Once `URL` points to Cloud Run, you can stop running `spechatch serve` locally. Every `spechatch` CLI command and IDE MCP server automatically talks to your HTTPS Cloud Run endpoint.

### Step 7 — Optional: Custom Domain (e.g. `incubator.yourdomain.com`)

Map a friendly subdomain directly in Cloud Run (or point a Cloudflare CNAME at your Cloud Run mapping):

```bash
gcloud beta run domain-mappings create \
  --service spechatch-incubator \
  --domain incubator.yourdomain.com \
  --region europe-west1
```

Follow the printed DNS record (`CNAME` or `A`/`AAAA`) at your DNS provider, wait for the managed TLS certificate to provision, then update `spechatch secret put URL https://incubator.yourdomain.com --shared`.

---

## Alternative Cloud Recipes

### Option B — Cloudflare Containers + Workers

If your domain and DNS already live on Cloudflare (requires the **Workers Paid** plan), wrap the same `spechatch incubator init` `Dockerfile` in a tiny `@cloudflare/containers` Worker:

1. Scaffold the `Dockerfile` (`spechatch incubator init`) and initialize a Wrangler project:
   ```bash
   npm install @cloudflare/containers
   ```
2. Add `wrangler.jsonc`:
   ```jsonc
   {
     "name": "spechatch-incubator",
     "main": "src/index.ts",
     "compatibility_date": "2026-01-01",
     "containers": [
       {
         "class_name": "IncubatorContainer",
         "image": "./Dockerfile",
         "max_instances": 3
       }
     ],
     "durable_objects": {
       "bindings": [
         { "name": "INCUBATOR", "class_name": "IncubatorContainer" }
       ]
     },
     "migrations": [
       { "tag": "v1", "new_sqlite_classes": ["IncubatorContainer"] }
     ]
   }
   ```
3. Add `src/index.ts`:
   ```ts
   import { Container, getContainer } from "@cloudflare/containers";

   export class IncubatorContainer extends Container {
     defaultPort = 8787;
     sleepAfter = "10m";
     envVars = { SPECHATCH_AUTH_ENABLED: "true" };
   }

   export default {
     async fetch(request: Request, env: Env): Promise<Response> {
       const container = getContainer(env.INCUBATOR, "primary");
       return container.fetch(request);
     },
   };
   ```
4. Store `SPECHATCH_DATABASE_URL` as a Wrangler secret (`npx wrangler secret put SPECHATCH_DATABASE_URL`), pass it into `envVars`, and deploy with `npx wrangler deploy`.

### Option C — Fly.io (Auto-Stop / Auto-Start Machines)

```bash
cd ~/spechatch-incubator-deploy
spechatch incubator init

# Generate fly.toml (select port 8787, auto-stop machines, region matching Neon)
fly launch --no-deploy --internal-port 8787

# Set runtime secrets
fly secrets set \
  SPECHATCH_AUTH_ENABLED=true \
  SPECHATCH_DATABASE_URL="postgresql://USER:PASS@HOST/DB?sslmode=require"

# Deploy
fly deploy
```

### Option D — Dockhold (Managed Postgres)

> Community-maintained recipe. Last tested on 2026-12-13 with `spechatch` 0.72.5.

Uses Dockhold's managed Postgres, so no external database is needed. That database is private to the app, so the superuser is created on first start with the headless bootstrap variables instead of [`spechatch admin init`](./cli-reference.md#spechatch-admin-init).

```bash
cd ~/spechatch-incubator-deploy
spechatch incubator init

# Dockhold sets PORT at runtime: listen on it instead of the fixed 8787
sed -i.bak 's|^CMD \["spechatch", "serve".*|CMD exec spechatch serve --host 0.0.0.0 --port ${PORT:-8787}|' Dockerfile && rm Dockerfile.bak

# Deploy the folder with a managed Postgres database (injected as DATABASE_URL)
npx dockhold login
npx dockhold deploy --name spechatch-incubator --db

# Generate the superuser's first shk_* API key
python3 -c "import secrets; print('shk_' + secrets.token_urlsafe(32))"
```

Then open the app's **Variables** page in the [Dockhold dashboard](https://app.dockhold.eu), add these values and press **Save & restart**:

| Name | Type | Value |
| :--- | :--- | :--- |
| `SPECHATCH_DATABASE_URL` | variable | `$(DATABASE_URL)` (maps the injected managed database URL, so the connection string is never copied out) |
| `SPECHATCH_AUTH_ENABLED` | variable | `true` |
| `SPECHATCH_ADMIN_USERNAME` | secret | `admin` |
| `SPECHATCH_ADMIN_PASSWORD` | secret | a strong password |
| `SPECHATCH_BOOTSTRAP_API_KEY` | secret | the `shk_*` key generated above |

Using an existing Neon database instead? Leave out `--db` and add `SPECHATCH_DATABASE_URL` as a secret with the Neon URL.

Verify and save the URL as in Step 6:

```bash
spechatch secret put API_KEY --shared   # paste the same shk_* key
SPECHATCH_URL="https://spechatch-incubator-<id>.dockhold.app" spechatch healthcheck
spechatch secret put URL https://spechatch-incubator-<id>.dockhold.app --shared
```

Once that works, remove `SPECHATCH_ADMIN_PASSWORD` and `SPECHATCH_BOOTSTRAP_API_KEY` from the app's **Variables** page and delete them under **Secrets**. The superuser and its key are already stored in the database, so the next restart keeps them.

---

## Upgrading & Troubleshooting

### Upgrading `spechatch` on Cloud Run

Whenever a new `spechatch` version ships on PyPI, regenerate the `Dockerfile` and redeploy — Alembic runs any new migrations automatically on startup:

```bash
cd ~/spechatch-incubator-deploy
spechatch incubator init --force
gcloud run deploy spechatch-incubator --source . --region europe-west1
```

### Common Issues & Fixes

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| Container fails startup with `Can't locate revision identified by '0009_...'` | Your Neon/Postgres DB already has a newer Alembic migration applied than the PyPI `spechatch` version inside the container. | Regenerate the Dockerfile pinned to a version `>=` your DB schema (`spechatch incubator init --version 0.63.0 --force`) and redeploy. |
| `FAILED_PRECONDITION: Billing account for project ... is not found` (`UREQ_PROJECT_BILLING_NOT_FOUND`) | GCP project has no billing account linked yet. | Run `gcloud billing accounts list` and `gcloud billing projects link <PROJECT_ID> --billing-account=<ACCOUNT_ID>`, then re-run `gcloud services enable`. |
| First request after idle takes 2–4 seconds | Normal cold start while Cloud Run + Neon wake from scale-to-zero. | Keep `--cpu-boost` enabled and deploy Cloud Run in the same region as your Neon database (or set `--min-instances 1` if zero cold start is required). |
| Need to inspect live startup or request errors | — | Run `gcloud run services logs read spechatch-incubator --region europe-west1 --limit 50`. |
