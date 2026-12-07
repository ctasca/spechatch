---
id: '000068'
kind: spec
title: Cloud Run and Docker Incubator deployment guide
status: done
version: 0.63.1
authors:
- ctasca
created: '2026-12-07 14:04'
updated: '2026-12-07 14:10'
files:
  - docs/cloud-deployment-guide.md
  - docs/images/cloud-run-deploy-healthcheck.png
  - docs/images/cloud-run-ping-json.png
  - docs/incubator-setup.md
  - README.md
tests:
  required: true
  files:
    - tests/test_readme_docs.py
---

# 000068 — Cloud Run & Docker Incubator Deployment Guide

## 1. Problem Statement

`docs/incubator-setup.md` explains how to run the Incubator locally or build a local Docker container, but teams deploying the Incubator to a managed cloud service need a battle-tested, step-by-step cloud deployment guide covering:
- **Primary recipe — Google Cloud Run + Neon PostgreSQL** (true scale-to-zero free tier, `spechatch incubator init`, Google Secret Manager, `gcloud run deploy --source .`, billing linkage, custom domain mapping, and real-world Alembic schema version alignment).
- **Alternative recipes** — **Cloudflare Containers + Workers** (for teams already on Cloudflare) and **Fly.io** (auto-stop/auto-start machines).
- Redacted real deployment screenshots (`cloud-run-deploy-healthcheck.png`, `cloud-run-ping-json.png`) with sensitive GCP project numbers and Cloud Build UUIDs obfuscated.

## 2. Scope & Structure

Create `docs/cloud-deployment-guide.md` covering:

1. **Architecture Overview** (Mermaid diagram: Developer CLI / IDE MCP / CI → HTTPS Cloud Run container `spechatch serve --host 0.0.0.0 --port 8787` with `SPECHATCH_AUTH_ENABLED=true` → Neon PostgreSQL + Google Secret Manager).
2. **Prerequisites & One-Time Database Bootstrap** (Neon connection string, one-time `spechatch admin init` from operator machine, never sharing `SPECHATCH_DATABASE_URL` with regular devs).
3. **Primary Recipe: Google Cloud Run + Neon (Verified Step-by-Step)**
   - Install & authenticate `gcloud`, create/select project (noting GCP project IDs use hyphens, not dots), link billing account (`gcloud billing accounts list` / `gcloud billing projects link`), enable APIs (`run`, `cloudbuild`, `secretmanager`, `artifactregistry`).
   - Scaffold `Dockerfile` & `.dockerignore` with `spechatch incubator init` (and `--version <X.Y.Z>` pinning).
   - Store `SPECHATCH_DATABASE_URL` in Google Secret Manager and grant `roles/secretmanager.secretAccessor` to the Cloud Run compute service account (plus quick-test `--set-env-vars` note).
   - Deploy with `gcloud run deploy --source . --port 8787 --min-instances 0 --max-instances 3 --concurrency 40 --cpu-boost --allow-unauthenticated --set-env-vars "SPECHATCH_AUTH_ENABLED=true" --set-secrets "SPECHATCH_DATABASE_URL=spechatch-database-url:latest"`.
   - Verify with `spechatch healthcheck` & `spechatch ping --json` (with redacted screenshots) and switch CLI + MCP over permanently via `spechatch secret put URL <HTTPS_URL> --shared` (no more local `spechatch serve` needed!).
   - Optional custom domain mapping (`incubator.yourdomain.com`).
4. **Alternative Cloud Recipes**
   - **Cloudflare Containers + Workers** (`wrangler.jsonc` + minimal `@cloudflare/containers` Worker proxy).
   - **Fly.io** (`fly launch` + `fly secrets set` + `auto_stop_machines`).
5. **Upgrading & Troubleshooting**
   - **Alembic revision mismatch on startup** (`Can't locate revision identified by '...'` when deploying an older PyPI `spechatch` version against a newer Neon schema — fix by upgrading/pinning `spechatch incubator init --version <latest>`).
   - Billing account not linked (`UREQ_PROJECT_BILLING_NOT_FOUND`).
   - Cold-start latency with Neon scale-to-zero (`--cpu-boost` + matching region).
   - Inspecting Cloud Run logs (`gcloud run services logs read`).

Also:
- Link `docs/cloud-deployment-guide.md` from `README.md` and `docs/incubator-setup.md`.
- Add an automated test in `tests/test_readme_docs.py` verifying `docs/cloud-deployment-guide.md` and its screenshots exist and cover the core cloud deployment steps.
- Wire `cloud-deployment-guide.md` into `spechatch-site` (`sync-docs.mjs` + `astro.config.mjs`) and verify the Starlight build.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `docs/cloud-deployment-guide.md`, **WHEN** a reader follows the Google Cloud Run + Neon recipe from top to bottom, **THEN** it includes the Mermaid architecture diagram, `gcloud` project/billing/API setup, `spechatch incubator init`, Google Secret Manager IAM binding, `gcloud run deploy --source .`, `spechatch healthcheck`/`ping --json` verification, and `spechatch secret put URL` switchover.
- [x] **AC-2:** **GIVEN** `docs/images/cloud-run-deploy-healthcheck.png` and `docs/images/cloud-run-ping-json.png`, **WHEN** inspected visually, **THEN** the GCP project number and Cloud Build UUID are cleanly obfuscated with no sensitive values exposed.
- [x] **AC-3:** **GIVEN** `docs/cloud-deployment-guide.md`, **WHEN** inspected, **THEN** it also includes concise recipes for Cloudflare Containers + Workers and Fly.io, plus the Troubleshooting section covering Alembic revision mismatch, billing linkage, and Cloud Run logs.
- [x] **AC-4:** **GIVEN** `README.md`, `docs/incubator-setup.md`, and `tests/test_readme_docs.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** the guide is linked from both docs, verified by an automated test, synced to `spechatch-site`, and all checks pass with 0 issues.

## 4. Out of Scope

- Terraform / Pulumi IaC modules.
- Modifying `spechatch incubator init`'s `Dockerfile` output (already works out-of-the-box with `--port 8787`).
