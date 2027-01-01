"""FastAPI routes for the Live Interactive Spec Board (E-0009 / 000121).

Implements:
  - Single-use 30s launch tickets (`POST /api/spechatch/v1/projects/{slug}/board/session`)
  - Atomic ticket redeem -> project-scoped HttpOnly cookie (`GET /ui/projects/{slug}/board/redeem`)
  - Strictly authenticated static board UI (`GET /ui/projects/{slug}/board` + `/ui/static/{asset}`)
  - Typed read-only board/graph JSON API (`GET /api/spechatch/v1/projects/{slug}/board/data`)
  - CSRF-guarded session logout (`POST /api/spechatch/v1/projects/{slug}/board/logout`)
"""

from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from pydantic import Field as PydanticField
from sqlmodel import Session, select

from spechatch.board_reports import (
    BoardReportError,
    BoardReportRequest,
    BoardReportResponse,
    generate_incubator_board_report,
)
from spechatch.incubator.active_runs import get_active_test_run_registry
from spechatch.incubator.crypto import hash_secret, new_id
from spechatch.incubator.dependencies import (
    PrincipalDep,
    SessionDep,
    anonymous_principal,
    assert_project_access,
    resolve_principal_from_api_key,
    unauthorized,
)
from spechatch.incubator.models import (
    ActiveTestRunView,
    BoardSession,
    DecisionLedgerRow,
    LessonLedgerRow,
    Project,
    SpecLedgerRow,
    SpecLink,
)
from spechatch.settings import get_settings

router = APIRouter(tags=["board"])

BOARD_COOKIE_NAME = "spechatch_board_session"
BOARD_CSRF_HEADER = "x-spechatch-board"
BOARD_TICKET_TTL_SECONDS = 30
BOARD_DEFAULT_SESSION_TTL_SECONDS = 28800

BOARD_CSP = (
    "default-src 'none'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'"
)

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_STATIC_ASSETS: dict[str, tuple[Path, str]] = {
    "board.js": (_STATIC_DIR / "board.js", "application/javascript; charset=utf-8"),
    "board.css": (_STATIC_DIR / "board.css", "text/css; charset=utf-8"),
    "spechatch-icon.svg": (_STATIC_DIR / "spechatch-icon.svg", "image/svg+xml"),
}

_DEFAULT_STATUS_ORDER: tuple[str, ...] = (
    "draft",
    "clarified",
    "approved",
    "in_progress",
    "in_review",
    "done",
    "wont_fix",
    "deferred",
    "abandoned",
)


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class BoardSessionRequest(BaseModel):
    """Optional parameters for minting a one-time Spec Board launch URL."""

    ttl_seconds: int | None = PydanticField(
        default=None,
        ge=300,
        le=86400,
    )
    view: Literal["board", "graph"] = "board"


class BoardSessionResponse(BaseModel):
    """Response returned by `POST /api/spechatch/v1/projects/{slug}/board/session`."""

    project_slug: str
    launch_url: str
    expires_in_seconds: int
    session_ttl_seconds: int


class BoardProjectMeta(BaseModel):
    slug: str
    name: str
    current_version: str | None = None


class BoardLinkItem(BaseModel):
    provider: str
    kind: str
    ref: str
    url: str
    title: str | None = None
    relation: str


class BoardLeaseInfo(BaseModel):
    claimed_by: str
    expires_at: datetime


class BoardNodeView(BaseModel):
    id: str
    kind: str
    title: str
    status: str
    epic_id: str | None = None
    estimate: int | None = None
    epic_points_total: int | None = None
    version: str | None = None
    owner: str | None = None
    depends_on: list[str] = PydanticField(default_factory=list)
    tasks_done: int = 0
    tasks_total: int = 0
    test_status: str = "none"
    health: str = "untested"
    needs_revalidation: bool = False
    stale_upstream_ids: list[str] = PydanticField(default_factory=list)
    closed_reason: str | None = None
    lease: BoardLeaseInfo | None = None
    links: list[BoardLinkItem] = PydanticField(default_factory=list)
    updated_at: datetime


class BoardEdgeView(BaseModel):
    source: str
    target: str
    kind: Literal["epic", "depends_on"]
    stale: bool = False


class BoardDecisionView(BaseModel):
    id: str
    status: str
    choice: str
    rejected: list[str] = PydanticField(default_factory=list)
    reason: str = ""
    scope: list[str] = PydanticField(default_factory=list)
    specs: list[str] = PydanticField(default_factory=list)
    version: str | None = None
    superseded_by: str | None = None


class BoardSummaryView(BaseModel):
    total: int = 0
    done: int = 0
    in_progress: int = 0
    regressed: int = 0
    active_leases: int = 0


class BoardLessonView(BaseModel):
    id: str
    title: str
    status: str = "active"
    severity: str = "medium"
    source_spec: str | None = None
    scope: list[str] = PydanticField(default_factory=list)
    tags: list[str] = PydanticField(default_factory=list)
    error_signature: str | None = None
    promoted_to: str | None = None
    file_path: str | None = None


class BoardDataResponse(BaseModel):
    project: BoardProjectMeta
    statuses: list[str] = PydanticField(default_factory=list)
    summary: BoardSummaryView = PydanticField(default_factory=BoardSummaryView)
    nodes: list[BoardNodeView] = PydanticField(default_factory=list)
    edges: list[BoardEdgeView] = PydanticField(default_factory=list)
    decisions: list[BoardDecisionView] = PydanticField(default_factory=list)
    lessons: list[BoardLessonView] = PydanticField(default_factory=list)
    active_test_runs: list[ActiveTestRunView] = PydanticField(default_factory=list)


class BoardLogoutResponse(BaseModel):
    revoked: bool = True


# ---------------------------------------------------------------------------
# Security & Auth Helpers
# ---------------------------------------------------------------------------


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def is_https_request(request: Request) -> bool:
    """Return True if the request arrived over HTTPS (directly or via reverse proxy)."""
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    if forwarded_proto:
        first_proto = forwarded_proto.split(",", 1)[0].strip().lower()
        if first_proto == "https":
            return True
    return request.url.scheme.lower() == "https"


def _apply_board_security_headers(response: Response) -> Response:
    response.headers["Content-Security-Policy"] = BOARD_CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    )
    return response


def _lookup_project_by_slug(session: Session, slug: str) -> Project | None:
    return session.exec(select(Project).where(Project.slug == slug)).first()


def resolve_board_cookie_session(
    request: Request,
    session: Session,
    slug: str,
) -> tuple[Project, BoardSession]:
    """Validate the project-scoped HttpOnly board cookie and return (Project, BoardSession)."""
    raw_cookie = request.cookies.get(BOARD_COOKIE_NAME)
    if not raw_cookie or not raw_cookie.strip():
        raise unauthorized("Board session cookie required. Launch via 'spechatch board'.")

    project = _lookup_project_by_slug(session, slug)
    if project is None or not project.is_active:
        raise unauthorized("Invalid or inactive board session.")

    cookie_hash = hash_secret(raw_cookie.strip())
    board_sess = session.exec(
        select(BoardSession).where(
            BoardSession.session_hash == cookie_hash,
            BoardSession.project_id == project.id,
        )
    ).first()
    if board_sess is None or board_sess.revoked_at is not None:
        raise unauthorized("Invalid or revoked board session.")

    now = datetime.now(UTC)
    if board_sess.session_expires_at is None or _as_utc(board_sess.session_expires_at) <= now:
        raise unauthorized("Board session expired. Re-launch via 'spechatch board'.")

    return project, board_sess


def _maybe_slide_board_session(
    request: Request,
    response: Response,
    session: Session,
    board_sess: BoardSession,
) -> bool:
    """Rotate and extend an active board cookie session when remaining TTL drops below 50% (000157, HF-0037)."""
    settings = get_settings()
    if not settings.board_session_sliding or board_sess.session_expires_at is None:
        return False

    now = datetime.now(UTC)
    current_expires = _as_utc(board_sess.session_expires_at)
    remaining_seconds = (current_expires - now).total_seconds()
    if remaining_seconds >= (board_sess.session_ttl_seconds / 2.0):
        return False

    max_expires = _as_utc(board_sess.created_at) + timedelta(
        seconds=settings.board_session_max_lifetime_seconds
    )
    target_expires = min(now + timedelta(seconds=board_sess.session_ttl_seconds), max_expires)
    if target_expires <= current_expires:
        return False

    new_session_token = secrets.token_urlsafe(32)
    board_sess.session_expires_at = min(current_expires, now + timedelta(seconds=60))
    rotated = BoardSession(
        id=new_id("bs"),
        project_id=board_sess.project_id,
        principal_id=board_sess.principal_id,
        principal_username=board_sess.principal_username,
        ticket_hash=None,
        ticket_expires_at=None,
        session_hash=hash_secret(new_session_token),
        session_expires_at=target_expires,
        session_ttl_seconds=board_sess.session_ttl_seconds,
        revoked_at=None,
        created_at=board_sess.created_at,
    )
    session.add(board_sess)
    session.add(rotated)
    session.commit()

    new_max_age = max(1, int((target_expires - now).total_seconds()))
    response.set_cookie(
        key=BOARD_COOKIE_NAME,
        value=new_session_token,
        max_age=new_max_age,
        path="/",
        httponly=True,
        samesite="strict",
        secure=is_https_request(request),
    )
    return True


def resolve_board_read_project(
    request: Request,
    session: Session,
    slug: str,
    *,
    response: Response | None = None,
) -> Project:
    """Authenticate read-only board/SSE access via Bearer API key OR project-scoped board cookie."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        raw_key = auth_header[7:].strip()
        if raw_key:
            principal = resolve_principal_from_api_key(raw_key, session)
            return assert_project_access(session, principal, slug, min_role="viewer")

    if request.cookies.get(BOARD_COOKIE_NAME):
        project, board_sess = resolve_board_cookie_session(request, session, slug)
        if response is not None:
            _maybe_slide_board_session(request, response, session, board_sess)
        return project

    if not get_settings().auth_enabled:
        return assert_project_access(session, anonymous_principal(), slug, min_role="viewer")

    raise unauthorized("Authentication required (Bearer API key or board session cookie).")


def _parse_str_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    except json.JSONDecodeError:
        pass
    return []


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/api/spechatch/v1/projects/{slug}/board/session",
    response_model=BoardSessionResponse,
)
def create_board_session(
    slug: str,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
    payload: BoardSessionRequest | None = None,
) -> BoardSessionResponse:
    """Mint a single-use 30s launch ticket for `spechatch board` (Bearer API key required)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    opts = payload or BoardSessionRequest()
    effective_ttl = (
        opts.ttl_seconds
        if opts.ttl_seconds is not None
        else get_settings().board_session_ttl_seconds
    )

    now = datetime.now(UTC)
    raw_ticket = secrets.token_urlsafe(32)
    row = BoardSession(
        id=new_id("bs"),
        project_id=project.id,
        principal_id=principal.id,
        principal_username=principal.username,
        ticket_hash=hash_secret(raw_ticket),
        ticket_expires_at=now + timedelta(seconds=BOARD_TICKET_TTL_SECONDS),
        session_hash=None,
        session_expires_at=None,
        session_ttl_seconds=effective_ttl,
        revoked_at=None,
        created_at=now,
    )
    session.add(row)
    session.commit()

    base_url = str(request.base_url).rstrip("/")
    if is_https_request(request) and base_url.startswith("http://"):
        base_url = "https://" + base_url[len("http://") :]
    fragment = "#view=graph" if opts.view == "graph" else ""
    launch_url = f"{base_url}/ui/projects/{project.slug}/board/redeem?ticket={raw_ticket}{fragment}"

    return BoardSessionResponse(
        project_slug=project.slug,
        launch_url=launch_url,
        expires_in_seconds=BOARD_TICKET_TTL_SECONDS,
        session_ttl_seconds=effective_ttl,
    )


@router.get("/ui/projects/{slug}/board/redeem")
def redeem_board_ticket(
    slug: str,
    request: Request,
    session: SessionDep,
    ticket: str = Query(..., min_length=16, max_length=256),
) -> RedirectResponse:
    """Atomically burn a single-use launch ticket, set HttpOnly cookie, and 303 redirect."""
    project = _lookup_project_by_slug(session, slug)
    if project is None or not project.is_active:
        raise unauthorized("Invalid or expired launch ticket.")

    now = datetime.now(UTC)
    t_hash = hash_secret(ticket.strip())
    board_sess = session.exec(
        select(BoardSession).where(
            BoardSession.ticket_hash == t_hash,
            BoardSession.project_id == project.id,
        )
    ).first()
    if (
        board_sess is None
        or board_sess.revoked_at is not None
        or board_sess.ticket_expires_at is None
        or _as_utc(board_sess.ticket_expires_at) <= now
    ):
        raise unauthorized("Invalid, expired, or already redeemed launch ticket.")

    raw_session_token = secrets.token_urlsafe(32)
    board_sess.ticket_hash = None
    board_sess.ticket_expires_at = None
    board_sess.session_hash = hash_secret(raw_session_token)
    board_sess.session_expires_at = now + timedelta(seconds=board_sess.session_ttl_seconds)
    session.add(board_sess)
    session.commit()

    resp = RedirectResponse(
        url=f"/ui/projects/{project.slug}/board",
        status_code=status.HTTP_303_SEE_OTHER,
    )
    resp.set_cookie(
        key=BOARD_COOKIE_NAME,
        value=raw_session_token,
        max_age=board_sess.session_ttl_seconds,
        path="/",
        httponly=True,
        samesite="strict",
        secure=is_https_request(request),
    )
    _apply_board_security_headers(resp)
    return resp


@router.get("/ui/projects/{slug}/board")
def serve_board_page(
    slug: str,
    request: Request,
    session: SessionDep,
) -> HTMLResponse:
    """Serve the static Spec Board HTML shell only to callers holding a valid project cookie."""
    _, board_sess = resolve_board_cookie_session(request, session, slug)
    html_path = _STATIC_DIR / "board.html"
    if not html_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Bundled board.html static asset is missing.",
        )
    resp = HTMLResponse(content=html_path.read_text(encoding="utf-8"))
    _maybe_slide_board_session(request, resp, session, board_sess)
    _apply_board_security_headers(resp)
    return resp


@router.get("/ui/static/{asset}")
def serve_board_static_asset(asset: str) -> Response:
    """Serve allowlisted static board assets from constant paths with zero path-expression taint."""
    entry = _STATIC_ASSETS.get(asset)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found.")
    asset_path, media_type = entry
    if not asset_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found.")
    resp = Response(content=asset_path.read_text(encoding="utf-8"), media_type=media_type)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.get(
    "/api/spechatch/v1/projects/{slug}/board/data",
    response_model=BoardDataResponse,
)
def get_board_data(
    slug: str,
    request: Request,
    response: Response,
    session: SessionDep,
) -> BoardDataResponse:
    """Return the typed Spec Board & Dependency Graph payload for a single project."""
    project = resolve_board_read_project(request, session, slug, response=response)
    now = datetime.now(UTC)

    spec_rows = list(
        session.exec(
            select(SpecLedgerRow)
            .where(SpecLedgerRow.project_id == project.id)
            .order_by(SpecLedgerRow.spec_id)
        ).all()
    )
    link_rows = list(session.exec(select(SpecLink).where(SpecLink.project_id == project.id)).all())
    decision_rows = list(
        session.exec(
            select(DecisionLedgerRow)
            .where(DecisionLedgerRow.project_id == project.id)
            .order_by(DecisionLedgerRow.decision_id)
        ).all()
    )
    lesson_rows = list(
        session.exec(
            select(LessonLedgerRow)
            .where(LessonLedgerRow.project_id == project.id)
            .order_by(LessonLedgerRow.lesson_id)
        ).all()
    )

    links_by_spec: dict[str, list[BoardLinkItem]] = {}
    for lr in link_rows:
        links_by_spec.setdefault(lr.spec_id, []).append(
            BoardLinkItem(
                provider=lr.provider,
                kind=lr.kind,
                ref=lr.ref,
                url=lr.url,
                title=lr.title,
                relation=lr.relation,
            )
        )

    known_ids = {r.spec_id for r in spec_rows}
    epic_points_by_id: dict[str, int] = {}
    for r in spec_rows:
        if r.epic_id and r.estimate is not None:
            epic_points_by_id[r.epic_id] = epic_points_by_id.get(r.epic_id, 0) + r.estimate
    nodes: list[BoardNodeView] = []
    edges: list[BoardEdgeView] = []
    observed_statuses: list[str] = []

    done_count = 0
    in_progress_count = 0
    regressed_count = 0
    active_leases_count = 0

    for row in spec_rows:
        if row.status not in observed_statuses:
            observed_statuses.append(row.status)
        if row.status == "done":
            done_count += 1
        elif row.status == "in_progress":
            in_progress_count += 1
        if row.health == "regressed" or row.test_status == "failed":
            regressed_count += 1

        lease_info: BoardLeaseInfo | None = None
        if (
            row.claimed_by
            and row.lease_expires_at is not None
            and _as_utc(row.lease_expires_at) > now
        ):
            lease_info = BoardLeaseInfo(
                claimed_by=row.claimed_by,
                expires_at=_as_utc(row.lease_expires_at),
            )
            active_leases_count += 1

        deps = _parse_str_list(row.depends_on_json)
        nodes.append(
            BoardNodeView(
                id=row.spec_id,
                kind=row.kind,
                title=row.title,
                status=row.status,
                epic_id=row.epic_id,
                estimate=row.estimate,
                epic_points_total=epic_points_by_id.get(row.spec_id)
                if row.kind == "epic"
                else None,
                version=row.version,
                owner=row.owner,
                depends_on=deps,
                tasks_done=row.tasks_done,
                tasks_total=row.tasks_total,
                test_status=row.test_status,
                health=row.health,
                closed_reason=row.closed_reason,
                lease=lease_info,
                links=links_by_spec.get(row.spec_id, []),
                updated_at=_as_utc(row.updated_at),
            )
        )

        if row.epic_id and row.epic_id in known_ids:
            edges.append(BoardEdgeView(source=row.epic_id, target=row.spec_id, kind="epic"))
        for dep_id in deps:
            if dep_id in known_ids:
                edges.append(BoardEdgeView(source=dep_id, target=row.spec_id, kind="depends_on"))

    ordered_statuses = [
        s
        for s in _DEFAULT_STATUS_ORDER
        if s in observed_statuses
        or s in ("draft", "clarified", "approved", "in_progress", "in_review", "done")
    ]
    for s in observed_statuses:
        if s not in ordered_statuses:
            ordered_statuses.append(s)

    decisions = [
        BoardDecisionView(
            id=d.decision_id,
            status=d.status,
            choice=d.choice,
            rejected=_parse_str_list(d.rejected_json),
            reason=d.reason,
            scope=_parse_str_list(d.scope_json),
            specs=_parse_str_list(d.specs_json),
            version=d.version,
            superseded_by=d.superseded_by,
        )
        for d in decision_rows
    ]

    lessons = [
        BoardLessonView(
            id=item.lesson_id,
            title=item.title,
            status=item.status,
            severity=item.severity,
            source_spec=item.source_spec,
            scope=_parse_str_list(item.scope_json),
            tags=_parse_str_list(item.tags_json),
            error_signature=item.error_signature,
            promoted_to=item.promoted_to,
            file_path=item.file_path,
        )
        for item in lesson_rows
    ]

    active_test_runs = [
        ActiveTestRunView(
            run_id=item.run_id,
            actor=item.actor,
            runner=item.runner,
            branch=item.branch,
            commit_sha=item.commit_sha,
            mode=item.mode,
            target_spec_ids=item.target_spec_ids,
            started_at=item.started_at,
            expires_at=item.expires_at,
        )
        for item in get_active_test_run_registry().list_active(project.slug, now=now)
    ]

    return BoardDataResponse(
        project=BoardProjectMeta(
            slug=project.slug,
            name=project.name,
            current_version=project.current_version,
        ),
        statuses=ordered_statuses,
        summary=BoardSummaryView(
            total=len(nodes),
            done=done_count,
            in_progress=in_progress_count,
            regressed=regressed_count,
            active_leases=active_leases_count,
        ),
        nodes=nodes,
        edges=edges,
        decisions=decisions,
        lessons=lessons,
        active_test_runs=active_test_runs,
    )


@router.post(
    "/api/spechatch/v1/projects/{slug}/board/logout",
    response_model=BoardLogoutResponse,
)
def logout_board_session(
    slug: str,
    request: Request,
    response: Response,
    session: SessionDep,
) -> BoardLogoutResponse:
    """Revoke the active project-scoped board session and clear the HttpOnly cookie."""
    if request.headers.get(BOARD_CSRF_HEADER) != "1":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing required CSRF guard header (X-SpecHatch-Board: 1).",
        )
    _, board_sess = resolve_board_cookie_session(request, session, slug)
    board_sess.revoked_at = datetime.now(UTC)
    session.add(board_sess)
    session.commit()

    response.delete_cookie(
        key=BOARD_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="strict",
        secure=is_https_request(request),
    )
    _apply_board_security_headers(response)
    return BoardLogoutResponse(revoked=True)


@router.post(
    "/api/spechatch/v1/projects/{slug}/board/reports",
    response_model=BoardReportResponse,
)
def generate_board_report(
    slug: str,
    body: BoardReportRequest,
    request: Request,
    response: Response,
    session: SessionDep,
) -> BoardReportResponse:
    """Generate a deterministic, read-only Board report from synced Incubator SQL rows."""
    project = resolve_board_read_project(request, session, slug)
    auth_header = request.headers.get("authorization", "")
    has_bearer = auth_header.lower().startswith("bearer ")
    if not has_bearer and request.headers.get(BOARD_CSRF_HEADER) != "1":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing required CSRF guard header (X-SpecHatch-Board: 1).",
        )

    spec_rows = list(
        session.exec(
            select(SpecLedgerRow)
            .where(SpecLedgerRow.project_id == project.id)
            .order_by(SpecLedgerRow.spec_id)
        ).all()
    )
    link_rows = list(session.exec(select(SpecLink).where(SpecLink.project_id == project.id)).all())
    decision_rows = list(
        session.exec(
            select(DecisionLedgerRow)
            .where(DecisionLedgerRow.project_id == project.id)
            .order_by(DecisionLedgerRow.decision_id)
        ).all()
    )
    lesson_rows = list(
        session.exec(
            select(LessonLedgerRow)
            .where(LessonLedgerRow.project_id == project.id)
            .order_by(LessonLedgerRow.lesson_id)
        ).all()
    )

    try:
        report = generate_incubator_board_report(
            project,
            spec_rows,
            decision_rows,
            lesson_rows,
            link_rows,
            body,
        )
    except BoardReportError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    _apply_board_security_headers(response)
    return report
