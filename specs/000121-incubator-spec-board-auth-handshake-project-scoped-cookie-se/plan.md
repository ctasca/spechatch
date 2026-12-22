# 000121 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/incubator/models.py`**
   - Add `BoardSession(SQLModel, table=True)` (`__tablename__ = prefixed_table_name("board_sessions")`) with SHA-256 `ticket_hash` and `session_hash` columns, `ticket_expires_at`, `session_expires_at`, `revoked_at`, and `project_id` FK.
2. **`src/spechatch/incubator/migrations/versions/0013_board_sessions.py`** *(new)*
   - Forward & reversible migration creating `board_sessions` with `ix_*_project_id`, `uq_*_ticket_hash`, and `uq_*_session_hash` (all indexed strings `<= 128` chars for MySQL `utf8mb4` safety).
3. **`src/spechatch/incubator/routes_board.py`** *(new)*
   - Helper `resolve_board_cookie_session(request, session, project_slug) -> BoardSession` (validates `spechatch_board_session` cookie hash, project match, non-revoked, non-expired; raises `401` otherwise).
   - Helper `resolve_board_read_access(request, session, slug)` (accepts either valid project-scoped board cookie **or** standard Bearer API key with `viewer`+ role).
   - Helper `is_https_request(request) -> bool` checking `request.url.scheme == "https"` or `X-Forwarded-Proto: https`.
   - Helper `_apply_board_security_headers(response)` attaching strict zero-`unsafe-inline` CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `COOP`, `CORP`, and `Permissions-Policy`.
   - Endpoints:
     - `POST /api/spechatch/v1/projects/{slug}/board/session`
     - `GET /ui/projects/{slug}/board/redeem`
     - `GET /ui/projects/{slug}/board`
     - `GET /ui/static/{asset}` (strict allowlist: `board.js`, `board.css`)
     - `GET /api/spechatch/v1/projects/{slug}/board/data`
     - `POST /api/spechatch/v1/projects/{slug}/board/logout`
4. **`src/spechatch/incubator/static/{board.html,board.js,board.css}`** *(new minimal placeholders for Child Spec 1; replaced with full enterprise UI in Child Spec 2)*
5. **`src/spechatch/incubator/routes_coordination.py`**
   - Update `GET /api/spechatch/v1/projects/{slug}/events` to accept `spechatch_board_session` cookie matching `{slug}` alongside Bearer API key auth.
6. **`src/spechatch/incubator/app.py`**
   - Mount `board_router` from `routes_board.py`.

## 2. Data Contracts & Dependencies

- Zero new dependencies (pure FastAPI + SQLModel + stdlib `hashlib`/`secrets`).
- Strict Pydantic response models: `BoardSessionRequest`, `BoardSessionResponse`, `BoardNodeView`, `BoardEdgeView`, `BoardDecisionView`, `BoardSummaryView`, `BoardDataResponse`.
- Board cookie is strictly read-only and never accepted by `get_current_principal` (so all mutating Incubator endpoints automatically reject it with `401`).

## 3. Test Strategy

- `tests/test_incubator_board_backend.py` *(new)*:
  - Full ticket → redeem → cookie → `/ui/projects/{slug}/board` + `/board/data` + `/events` SSE flow.
  - Security tests: ticket replay rejected (`401`), expired ticket rejected (`401`), cross-project cookie rejected (`401`), mutating endpoint rejects board cookie (`401`), Safari local HTTP (`secure=False`) vs HTTPS / `X-Forwarded-Proto: https` (`secure=True`), logout + CSRF header enforcement (`403` without `X-SpecHatch-Board: 1`), strict CSP & security headers assertion, and static asset path-traversal rejection (`404`).
- `tests/test_incubator_migrations.py`: Verify `0013_board_sessions` upgrade & downgrade cleanly.
