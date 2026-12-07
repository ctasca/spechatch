# Tasks — 000068: Cloud Run & Docker Incubator Deployment Guide

- [x] **T-1:** Redact sensitive GCP project number and build UUID in screenshots and save to `docs/images/cloud-run-deploy-healthcheck.png` and `docs/images/cloud-run-ping-json.png`.
- [x] **T-2:** Author `docs/cloud-deployment-guide.md` (Cloud Run + Neon primary recipe, Cloudflare Containers + Fly.io alternatives, troubleshooting).
- [x] **T-3:** Link `docs/cloud-deployment-guide.md` from `README.md` and `docs/incubator-setup.md`.
- [x] **T-4:** Add doc-integrity test in `tests/test_readme_docs.py`.
- [x] **T-5:** Wire `cloud-deployment-guide.md` into `spechatch-site` and verify build.
- [x] **T-6:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
