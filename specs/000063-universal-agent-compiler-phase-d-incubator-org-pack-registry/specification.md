---
id: '000063'
kind: spec
title: 'Universal Agent Compiler Phase D: Incubator Org Pack Registry (spechatch agents push / pull)'
status: done
epic_id: E-0003
depends_on:
- '000062'
version: 0.61.0
authors:
- ctasca
created: '2026-12-06 12:43'
updated: '2026-12-06 12:53'
files:
  - src/spechatch/incubator/models.py
  - src/spechatch/incubator/migrations/versions/0009_org_agent_packs.py
  - src/spechatch/incubator/routes_orgs.py
  - src/spechatch/incubator/app.py
  - src/spechatch/client.py
  - src/spechatch/agent_compiler.py
  - src/spechatch/cli.py
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_incubator_org_packs.py
    - tests/test_incubator_migrations.py
    - tests/test_readme_docs.py
---

# 000063 — Universal Agent Compiler Phase D: Incubator Org Pack Registry (`spechatch agents push` / `pull`)

## 1. Intent & Problem

Phases A–C (`000060`–`000062`) make AI agent rules and skills uniform across 9 IDEs inside a single repository. Multi-repo organizations running a shared `spechatch` Incubator server also need a zero-extra-infrastructure way to publish versioned, security-audited org-wide rule/skill bundles once and pull them into any repository — without copy-pasting across repos or managing Git submodules.

Phase D adds a lightweight **Org Pack Registry** directly to the existing FastAPI + SQLModel + Alembic Incubator server (`<prefix>org_agent_packs`) along with `spechatch agents push`, `spechatch agents pull`, and `spechatch agents registry` CLI commands.

## 2. Scope & Non-Goals

### In Scope
- **Database Model & Alembic Migration (`src/spechatch/incubator/models.py`, `0009_org_agent_packs.py`):**
  - Add `OrgAgentPack` SQLModel table (`<prefix>org_agent_packs`, Postgres/MySQL/SQLite compatible with explicit string lengths & `render_as_batch=True`):
    - `id` (`pk`), `name` (indexed), `version` (SemVer string), unique `(name, version)`
    - `description`, `files_json` (JSON map of relative posix path → UTF-8 file text), `content_sha256` (deterministic SHA-256 over sorted `(rel_path, content)` pairs)
    - `published_by`, `created_at`, `updated_at`
- **Incubator API (`src/spechatch/incubator/routes_orgs.py`, wired in `app.py`):**
  - `POST /api/spechatch/v1/orgs/packs` (`superuser` or any project `owner`/`maintainer` when auth enabled; open in local open mode):
    - Validates pack `name` (`^[a-z0-9][a-z0-9_-]*$`), `version`, non-empty `files`, safe relative file paths (rejects `..` or absolute paths), and runs Layer 1 security audit server-side (rejects `high`/`critical` findings with HTTP `400`).
    - Computes deterministic `content_sha256` and upserts `(name, version)` (returns `201 Created`).
  - `GET /api/spechatch/v1/orgs/packs` (authenticated user or open mode): lists published org packs (latest version per pack by default, or all versions with `?all_versions=true`).
  - `GET /api/spechatch/v1/orgs/packs/{name}` (authenticated user or open mode): returns pack metadata + `files` map + `content_sha256` (optional `?version=X.Y.Z`, defaults to latest published version; `404` if not found).
  - `DELETE /api/spechatch/v1/orgs/packs/{name}/{version}` (`superuser` only when auth enabled): deletes a published pack version (`200 OK` or `404`).
- **Client (`src/spechatch/client.py`):**
  - Add `publish_org_pack()`, `list_org_packs()`, `get_org_pack()`, and `delete_org_pack()` on `IncubatorClient`.
- **Pack Packaging & Local Pull (`src/spechatch/agent_compiler.py`):**
  - `collect_pack_files_for_push(pack_dir)` — collects UTF-8 files from `.spechatch/packs/<name>` (or custom `--dir`), computes deterministic `content_sha256`, and runs Layer 1 security gate locally before upload.
  - `install_org_pack_locally(pack_payload, cwd, *, dest_dir=None, security_gate=True)` — verifies `content_sha256` integrity, runs local Layer 1 security gate before writing, writes files safely into `.spechatch/packs/<name>/` (or `--dest`), and stamps `.spechatch-source.json` provenance (`source: "incubator"`, `version`, `content_sha256`).
- **CLI (`src/spechatch/cli.py` + `docs/cli-reference.md`):**
  - `spechatch agents push <name> --version <VER> [--dir PATH] [--description TEXT]`
  - `spechatch agents pull <name> [--version VER] [--sync]`
  - `spechatch agents registry [--all-versions]` (lists org packs published on the Incubator)
  - Regenerate `docs/cli-reference.md`.
- **Tests (`tests/test_incubator_org_packs.py`, `tests/test_incubator_migrations.py`):**
  - Test migration `0009_org_agent_packs` cleanly upgrades from `0008`.
  - Test `POST/GET/DELETE /api/spechatch/v1/orgs/packs` RBAC (viewer can list/pull, developer denied publish `403`, maintainer/superuser can publish `201`, server-side security gate rejects prompt-injection with `400`).
  - Test end-to-end CLI `spechatch agents push` → `spechatch agents registry` → `spechatch agents pull --sync` in a second repo verifying SHA-256 check, `.spechatch-source.json` provenance, and compiled IDE targets.

### Out of Scope
- Binary asset hosting inside `org_agent_packs` (text/Markdown/script files only for clean JSON storage and server-side security auditing).
- Public internet registry federation (org packs are scoped to a team's own Incubator instance).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** an Incubator server migrated through `0009_org_agent_packs` and a `maintainer` or `superuser` principal, **WHEN** `spechatch agents push acme-rules --version 1.0.0` runs, **THEN** the pack files are audited, stored in `<prefix>org_agent_packs` with a deterministic `content_sha256`, and listed by `spechatch agents registry`.
- [x] **AC-2:** **GIVEN** `acme-rules@1.0.0` is published on the Incubator, **WHEN** another repository runs `spechatch agents pull acme-rules --sync`, **THEN** the client verifies `content_sha256`, runs the local Layer 1 security gate, writes files + `.spechatch-source.json` into `.spechatch/packs/acme-rules/`, and compiles them cleanly across configured IDE targets.
- [x] **AC-3:** **GIVEN** a pack containing a prompt-injection payload or leaked secret, **WHEN** `POST /api/spechatch/v1/orgs/packs` is called directly, **THEN** the server rejects it with HTTP `400` and persists zero rows.
- [x] **AC-4:** **GIVEN** `SPECHATCH_AUTH_ENABLED=true`, **WHEN** a `viewer` or `developer` attempts `POST /api/spechatch/v1/orgs/packs`, **THEN** the server rejects the request with `403 Forbidden` while allowing `GET /api/spechatch/v1/orgs/packs/{name}`, and `make check` + `spechatch verify` pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Tampered checksum on pull:** If the response's `content_sha256` does not match the recomputed hash of `files`, `install_org_pack_locally()` aborts with `AgentSyncError` before writing any file.
- **Path traversal in `files`:** Both server (`400`) and client (`AgentSyncError`) reject any relative file path containing `..`, leading `/`, or Windows drive prefixes.
- **Empty registry:** `spechatch agents registry` prints `No org agent packs published on the Incubator.` and exits `0`.

## 5. Clarifications / Open Questions

None — all requirements were defined in `BS-0005` and `E-0003`.
