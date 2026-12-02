---
id: '000047'
kind: spec
title: Incubator Management CLI (user, key, project, member, audit) and PATCH Endpoints
status: done
version: 0.46.0
authors:
- ctasca
created: '2026-12-02 13:07'
updated: '2026-12-02 13:17'
files:
  - src/spechatch/incubator/models.py
  - src/spechatch/incubator/dependencies.py
  - src/spechatch/incubator/routes_auth.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - README.md
tests:
  required: true
  files:
    - tests/test_incubator_mgmt_cli.py
---

# 000047 — Incubator Management CLI (`user`, `key`, `project`, `member`, `audit`) and `PATCH` Endpoints

## 1. Intent & Problem

Although the Incubator server already exposes RBAC REST endpoints for users, API keys, projects, memberships, and audit logs, operators currently have no CLI commands to manage them (only DB-direct break-glass `spechatch admin` and Docker-scaffolding `spechatch incubator init`), and the server lacks `PATCH /users/{user_id}` and `PATCH /projects/{slug}` for updating or deactivating accounts and projects.

Extending `spechatch incubator` with full management subcommands (`user`, `key`, `project`, `member`, `audit`) plus `PATCH` endpoints lets teams operate a multi-project Incubator 100% from the CLI with zero raw `curl` calls.

## 2. Scope & Non-Goals

### In Scope
- Server endpoints in `src/spechatch/incubator/routes_auth.py` + schemas in `src/spechatch/incubator/models.py`:
  - `PATCH /api/spechatch/v1/users/{user_id}` (`USERS_MANAGE` / superuser only): updates `full_name`, `role`, `is_active`; refuses to demote or deactivate the last remaining active superuser (`409 Conflict`); records `user.update` in `auth_audit_events`.
  - `PATCH /api/spechatch/v1/projects/{slug}` (project `owner` or `superuser` only): updates `name`, `description`, `is_active`; records `project.update` in `auth_audit_events`.
- `IncubatorClient` management methods in `src/spechatch/client.py`:
  - `list_users`, `create_user`, `update_user`, `resolve_user_id`
  - `list_api_keys`, `create_api_key`, `revoke_api_key`
  - `list_projects`, `get_project`, `create_project`, `update_project`
  - `list_project_members`, `add_project_member`, `remove_project_member`
  - `list_audit_events`
- CLI subcommands under `spechatch incubator` in `src/spechatch/cli.py` (+ `manpage.py` & `README.md`):
  - `spechatch incubator user <create | list | update | activate | deactivate>`
  - `spechatch incubator key <create | list | revoke>`
  - `spechatch incubator project <create | list | show | update | activate | deactivate>`
  - `spechatch incubator member <add | list | remove>`
  - `spechatch incubator audit [--limit N]`
- Comprehensive unit tests in `tests/test_incubator_mgmt_cli.py`.

### Out of Scope
- Hard-deleting users or projects (deactivation preserves audit trail and foreign-key integrity).
- Interactive web UI for user/project administration.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a superuser calling `PATCH /api/spechatch/v1/users/{user_id}`, **WHEN** updating `full_name`, `role`, or `is_active`, **THEN** the user record is updated and audited, while attempting to deactivate or demote the last active superuser returns `409 Conflict` (and non-superusers receive `403 Forbidden`).
- [x] **AC-2:** **GIVEN** a project `owner` or `superuser` calling `PATCH /api/spechatch/v1/projects/{slug}`, **WHEN** updating `name`, `description`, or `is_active`, **THEN** the project is updated and audited (while `developer` or `viewer` members receive `403 Forbidden`).
- [x] **AC-3:** **GIVEN** `spechatch incubator user|key|project|member|audit`, **WHEN** invoked against an Incubator server (using either user IDs or usernames), **THEN** each subcommand performs the corresponding REST operation and supports `--json` output cleanly.
- [x] **AC-4:** **GIVEN** the full test suite and verification checks, **WHEN** `make check` and `spechatch verify` run, **THEN** all lint, typecheck, test, and verification checks pass with 0 issues.
