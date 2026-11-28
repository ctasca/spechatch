---
id: BUG-0003
kind: bugfix
title: Expose HTTPBearer security scheme in OpenAPI for Swagger UI Authorize button
status: done
version: 0.12.2
authors:
- carlo.tasca
created: 2026-11-28 13:18
updated: 2026-11-28 13:18
tests:
  required: true
  pytest:
  - tests/test_incubator_auth_and_projects.py
---

# BUG-0003 — Expose HTTPBearer security scheme in OpenAPI for Swagger UI Authorize button

## 1. Problem

`get_current_principal()` in `src/spechatch/incubator/dependencies.py` read the raw `Authorization` header directly instead of declaring a FastAPI `HTTPBearer(auto_error=False)` security dependency. As a result, `/openapi.json` omitted `components.securitySchemes.BearerAuth` and Swagger UI (`/docs`) did not render an **Authorize** button.

## 2. Fix

- Declare `_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="BearerAuth", ...)` and inject `credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)] = None` into `get_current_principal()`.
- Preserve `SPECHATCH_AUTH_ENABLED=false` open mode seamlessly via `auto_error=False`.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a client requests `/openapi.json`, THE SYSTEM SHALL include `components.securitySchemes.BearerAuth` (`type: "http"`, `scheme: "bearer"`), enabling the Swagger UI **Authorize** button at `/docs`.
- [x] **AC-2:** WHEN `SPECHATCH_AUTH_ENABLED=false`, THE SYSTEM SHALL continue permitting unauthenticated requests in solo local open mode.
