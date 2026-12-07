# Plan — 000068: Cloud Run & Docker Incubator Deployment Guide

1. Redact sensitive values (GCP project number `158635111505` and Cloud Build UUID) from the two Cloud Run screenshots into `docs/images/cloud-run-deploy-healthcheck.png` and `docs/images/cloud-run-ping-json.png`, and visually verify both images.
2. Author `docs/cloud-deployment-guide.md` with Mermaid architecture diagram, verified Google Cloud Run + Neon step-by-step recipe, Cloudflare Containers + Workers recipe, Fly.io recipe, and real-world troubleshooting (including Alembic revision mismatch).
3. Link `docs/cloud-deployment-guide.md` from `README.md` and `docs/incubator-setup.md`.
4. Add `test_cloud_deployment_guide_exists_and_covers_recipes` in `tests/test_readme_docs.py`.
5. Wire `cloud-deployment-guide.md` into `spechatch-site` (`sync-docs.mjs` + `astro.config.mjs`) and verify `npm run sync-docs && npm run build`.
6. Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
