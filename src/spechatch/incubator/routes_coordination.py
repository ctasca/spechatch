"""Coordination routes: human checkpoints, living revisions, soft leases, epics DAG, context, SSE."""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from spechatch.incubator.active_runs import TestRunMode, get_active_test_run_registry
from spechatch.incubator.crypto import new_id
from spechatch.incubator.database import get_db_engine
from spechatch.incubator.dependencies import (
    PrincipalDep,
    SessionDep,
    assert_project_access,
)
from spechatch.incubator.events import get_event_bus
from spechatch.incubator.models import (
    ActiveTestRunView,
    ApprovalCreateRequest,
    ApprovalView,
    ClaimRequest,
    ClaimView,
    ContextResponse,
    DecisionLedgerRow,
    DecisionLedgerView,
    EpicNextResponse,
    EpicProgressView,
    FinishTestRunRequest,
    FinishTestRunResponse,
    IncubatorEvent,
    IngestTestsRequest,
    IngestTestsResponse,
    LessonLedgerRow,
    LessonLedgerView,
    ProjectSettings,
    ProjectSettingsUpdateRequest,
    ProjectSettingsView,
    ProjectWebhook,
    ReviseRequest,
    RevisionView,
    RoadmapRowView,
    SpecApproval,
    SpecLedgerRow,
    SpecLink,
    SpecRevision,
    SpecTestRun,
    StartTestRunRequest,
    WebhookCreateRequest,
    WebhookDelivery,
    WebhookDeliveryView,
    WebhookUpdateRequest,
    WebhookView,
)
from spechatch.incubator.notifier import (
    WebhookValidationError,
    batch_webhook_events,
    deliver_single_webhook,
    schedule_webhook_dispatch,
    validate_webhook_template,
    validate_webhook_url,
)
from spechatch.incubator.routes_board import resolve_board_read_project
from spechatch.incubator.routes_ledger import (
    is_lease_active,
    parse_json_list,
    to_roadmap_view,
)
from spechatch.settings import get_settings

router = APIRouter(prefix="/api/spechatch/v1/projects/{slug}", tags=["coordination"])

_COMPLETE_STATUSES = {"done", "shipped", "promoted"}
_CLOSED_STATUSES = {"deferred", "abandoned", "wont_fix", "superseded"}
_ACTIVE_STATUSES = {"in_progress", "in_review", "blocked"}


def _status_category(status_name: str) -> str:
    lowered = status_name.lower()
    if lowered in _COMPLETE_STATUSES:
        return "complete"
    if lowered in _CLOSED_STATUSES:
        return "closed"
    if lowered in _ACTIVE_STATUSES:
        return "active"
    return "open"


def _get_spec_or_404(
    session: SessionDep, project_id: str, slug: str, spec_id: str
) -> SpecLedgerRow:
    row = session.exec(
        select(SpecLedgerRow).where(
            SpecLedgerRow.project_id == project_id,
            SpecLedgerRow.spec_id == spec_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spec '{spec_id}' not found in project '{slug}'.",
        )
    return row


def _to_approval_view(row: SpecApproval) -> ApprovalView:
    return ApprovalView(
        id=row.id,
        spec_id=row.spec_id,
        phase=row.phase,
        actor_id=row.actor_id,
        actor_username=row.actor_username,
        actor_type=row.actor_type,
        content_hash=row.content_hash,
        constitution_hash=row.constitution_hash,
        comment=row.comment,
        created_at=row.created_at,
    )


def _to_revision_view(row: SpecRevision) -> RevisionView:
    return RevisionView(
        id=row.id,
        spec_id=row.spec_id,
        rev=row.rev,
        actor_id=row.actor_id,
        summary=row.summary,
        added=parse_json_list(row.delta_added_json),
        modified=parse_json_list(row.delta_modified_json),
        removed=parse_json_list(row.delta_removed_json),
        previous_content_hash=row.previous_content_hash,
        created_at=row.created_at,
    )


def _compute_epic_progress(
    epic_row: SpecLedgerRow,
    all_rows: list[SpecLedgerRow],
    *,
    now: datetime,
) -> tuple[EpicProgressView, list[RoadmapRowView]]:
    by_id = {r.spec_id: r for r in all_rows}
    children = [r for r in all_rows if r.epic_id == epic_row.spec_id]

    done_count = 0
    active_count = 0
    open_count = 0
    closed_count = 0
    ready_rows: list[RoadmapRowView] = []
    blocked_count = 0

    for child in children:
        cat = _status_category(child.status)
        if cat == "complete":
            done_count += 1
        elif cat == "closed":
            closed_count += 1
        elif cat == "active":
            active_count += 1
            if child.status.lower() == "blocked":
                blocked_count += 1
        else:
            open_count += 1
            deps = parse_json_list(child.depends_on_json)
            deps_satisfied = all(
                (dep in by_id and _status_category(by_id[dep].status) == "complete") for dep in deps
            )
            if deps_satisfied and not is_lease_active(child, now=now):
                ready_rows.append(to_roadmap_view(child, now=now))
            elif not deps_satisfied:
                blocked_count += 1

    required_total = len(children) - closed_count
    if required_total > 0 and done_count == required_total:
        derived_status = "ready_to_close"
    elif active_count > 0 or done_count > 0:
        derived_status = "in_progress"
    else:
        derived_status = "draft"

    progress = EpicProgressView(
        epic_id=epic_row.spec_id,
        title=epic_row.title,
        status=epic_row.status,
        derived_status=derived_status,
        total=len(children),
        done=done_count,
        active=active_count,
        open=open_count,
        closed=closed_count,
        ready=len(ready_rows),
        blocked=blocked_count,
        children=[to_roadmap_view(c, now=now) for c in children],
    )
    return progress, ready_rows


# ==============================================================================
# Human Checkpoints (`approvals`)
# ==============================================================================


@router.post(
    "/specs/{spec_id}/approvals",
    response_model=ApprovalView,
    status_code=status.HTTP_201_CREATED,
)
def approve_spec(
    slug: str,
    spec_id: str,
    payload: ApprovalCreateRequest,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
) -> ApprovalView:
    """Record a human checkpoint approval bound to `phase`, `content_hash`, and `constitution_hash`."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")
    proj_settings = _get_or_create_project_settings(session, project.id)
    if (
        get_settings().auth_enabled
        and proj_settings.require_human_approval
        and principal.actor_type != "human"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Human checkpoint approvals require a 'human' API key (agent/ci keys are forbidden).",
        )

    row = _get_spec_or_404(session, project.id, slug, spec_id)
    now = datetime.now(UTC)

    approval = SpecApproval(
        id=new_id("apr"),
        project_id=project.id,
        spec_id=spec_id,
        phase=payload.phase,
        actor_id=principal.id,
        actor_username=principal.username,
        actor_type=principal.actor_type,
        content_hash=payload.content_hash or row.content_hash,
        constitution_hash=payload.constitution_hash or row.constitution_hash,
        comment=payload.comment,
        created_at=now,
    )
    if payload.constitution_hash:
        row.constitution_hash = payload.constitution_hash
    row.updated_at = now
    session.add(approval)
    session.add(row)
    session.commit()
    session.refresh(approval)

    ev = get_event_bus().publish(
        event="spec.approved",
        project_slug=project.slug,
        spec_id=spec_id,
        actor=principal.username,
        next_action=f"Proceed past '{payload.phase}' phase",
        data={
            "phase": payload.phase,
            "content_hash": approval.content_hash,
            "title": row.title,
            "kind": row.kind,
            "status": row.status,
            "version": row.version,
        },
    )
    schedule_webhook_dispatch(background_tasks, session, project.id, ev)
    return _to_approval_view(approval)


@router.get("/specs/{spec_id}/approvals", response_model=list[ApprovalView])
def list_spec_approvals(
    slug: str,
    spec_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[ApprovalView]:
    """List immutable checkpoint approvals for a spec."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    _get_spec_or_404(session, project.id, slug, spec_id)
    rows = session.exec(
        select(SpecApproval)
        .where(SpecApproval.project_id == project.id, SpecApproval.spec_id == spec_id)
        .order_by(col(SpecApproval.created_at))
    ).all()
    return [_to_approval_view(r) for r in rows]


# ==============================================================================
# Living Revisions (`revise` / `revisions`)
# ==============================================================================


@router.post(
    "/specs/{spec_id}/revise",
    response_model=RevisionView,
    status_code=status.HTTP_201_CREATED,
)
def revise_spec(
    slug: str,
    spec_id: str,
    payload: ReviseRequest,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
) -> RevisionView:
    """Open a new living revision (`rev + 1`) with Change Deltas and reopen completed specs."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    row = _get_spec_or_404(session, project.id, slug, spec_id)
    now = datetime.now(UTC)

    next_rev = row.rev + 1
    revision = SpecRevision(
        id=new_id("rev"),
        project_id=project.id,
        spec_id=spec_id,
        rev=next_rev,
        actor_id=principal.id,
        summary=payload.summary,
        delta_added_json=json.dumps(payload.added),
        delta_modified_json=json.dumps(payload.modified),
        delta_removed_json=json.dumps(payload.removed),
        previous_content_hash=row.content_hash,
        created_at=now,
    )
    row.rev = next_rev
    if _status_category(row.status) == "complete":
        row.status = "in_progress"
    row.updated_at = now

    session.add(revision)
    session.add(row)
    session.commit()
    session.refresh(revision)

    ev = get_event_bus().publish(
        event="spec.revised",
        project_slug=project.slug,
        spec_id=spec_id,
        actor=principal.username,
        next_action=f"Update tests and re-approve rev {next_rev}",
        data={
            "rev": next_rev,
            "summary": payload.summary,
            "title": row.title,
            "kind": row.kind,
            "status": row.status,
            "version": row.version,
        },
    )
    schedule_webhook_dispatch(background_tasks, session, project.id, ev)

    # 000135: Publish post-commit spec.needs_revalidation SSE for downstream dependents
    all_proj_rows = list(
        session.exec(select(SpecLedgerRow).where(SpecLedgerRow.project_id == project.id)).all()
    )
    downstream_ids = sorted(
        r.spec_id
        for r in all_proj_rows
        if r.spec_id != spec_id and spec_id in parse_json_list(r.depends_on_json)
    )
    if downstream_ids:
        get_event_bus().publish(
            event="spec.needs_revalidation",
            project_slug=project.slug,
            spec_id=spec_id,
            actor=principal.username,
            next_action=f"Revalidate downstream specs: {', '.join(downstream_ids)}",
            data={
                "upstream_spec_id": spec_id,
                "downstream_spec_ids": downstream_ids,
                "rev": revision.rev,
            },
        )

    return _to_revision_view(revision)


@router.get("/specs/{spec_id}/revisions", response_model=list[RevisionView])
def list_spec_revisions(
    slug: str,
    spec_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[RevisionView]:
    """List revision history and Change Deltas for a spec."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    _get_spec_or_404(session, project.id, slug, spec_id)
    rows = session.exec(
        select(SpecRevision)
        .where(SpecRevision.project_id == project.id, SpecRevision.spec_id == spec_id)
        .order_by(col(SpecRevision.rev))
    ).all()
    return [_to_revision_view(r) for r in rows]


# ==============================================================================
# Soft Advisory Leases (`claim`)
# ==============================================================================


_CLAIM_LOCK = threading.Lock()


@router.post("/specs/{spec_id}/claim", response_model=ClaimView)
def claim_spec(
    slug: str,
    spec_id: str,
    payload: ClaimRequest,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
) -> ClaimView:
    """Acquire or renew a soft advisory TTL lease on a spec."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    proj_settings = _get_or_create_project_settings(session, project.id)
    if payload.ttl_seconds > proj_settings.max_lease_ttl_seconds:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Requested lease TTL ({payload.ttl_seconds}s) exceeds project maximum "
                f"({proj_settings.max_lease_ttl_seconds}s)."
            ),
        )

    with _CLAIM_LOCK:
        session.expire_all()
        stmt = select(SpecLedgerRow).where(
            SpecLedgerRow.project_id == project.id,
            SpecLedgerRow.spec_id == spec_id,
        )
        bind = session.get_bind()
        if bind is not None and bind.dialect.name in {"postgresql", "mysql"}:
            stmt = stmt.with_for_update()
        row = session.exec(stmt).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Spec '{spec_id}' not found in project '{slug}'.",
            )
        now = datetime.now(UTC)

        if (
            is_lease_active(row, now=now)
            and row.claimed_by != principal.username
            and not payload.force
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Spec '{spec_id}' is currently leased by '{row.claimed_by}' "
                    f"until {row.lease_expires_at}."
                ),
            )

        expires_at = now + timedelta(seconds=payload.ttl_seconds)
        row.claimed_by = principal.username
        row.lease_expires_at = expires_at
        row.updated_at = now
        session.add(row)
        session.commit()
        session.refresh(row)

    ev = get_event_bus().publish(
        event="spec.claimed",
        project_slug=project.slug,
        spec_id=spec_id,
        actor=principal.username,
        next_action="Implement and submit tests before lease expires",
        data={
            "ttl_seconds": payload.ttl_seconds,
            "title": row.title,
            "kind": row.kind,
            "status": row.status,
            "version": row.version,
        },
    )
    schedule_webhook_dispatch(background_tasks, session, project.id, ev)
    return ClaimView(
        spec_id=spec_id,
        claimed_by=row.claimed_by,
        lease_expires_at=row.lease_expires_at,
        active=True,
    )


@router.delete("/specs/{spec_id}/claim", response_model=ClaimView)
def release_claim(
    slug: str,
    spec_id: str,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
) -> ClaimView:
    """Release an active soft advisory lease on a spec."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    row = _get_spec_or_404(session, project.id, slug, spec_id)
    row.claimed_by = None
    row.lease_expires_at = None
    row.updated_at = datetime.now(UTC)
    session.add(row)
    session.commit()

    ev = get_event_bus().publish(
        event="spec.released",
        project_slug=project.slug,
        spec_id=spec_id,
        actor=principal.username,
        next_action="Spec is available for another agent or developer",
        data={
            "title": row.title,
            "kind": row.kind,
            "status": row.status,
            "version": row.version,
        },
    )
    schedule_webhook_dispatch(background_tasks, session, project.id, ev)
    return ClaimView(spec_id=spec_id, claimed_by=None, lease_expires_at=None, active=False)


# ==============================================================================
# Epics DAG & Progress Roll-Up
# ==============================================================================


@router.get("/epics/{epic_id}", response_model=EpicProgressView)
def get_epic_progress(
    slug: str,
    epic_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> EpicProgressView:
    """Return dynamic progress roll-up for an epic based on its child specs."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    epic_row = _get_spec_or_404(session, project.id, slug, epic_id)
    all_rows = list(
        session.exec(
            select(SpecLedgerRow)
            .where(SpecLedgerRow.project_id == project.id)
            .order_by(col(SpecLedgerRow.spec_id))
        ).all()
    )
    progress, _ = _compute_epic_progress(epic_row, all_rows, now=datetime.now(UTC))
    return progress


@router.get("/epics/{epic_id}/next", response_model=EpicNextResponse)
def get_epic_next(
    slug: str,
    epic_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> EpicNextResponse:
    """Return all unblocked, unleased child specs ready for parallel dispatch."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    epic_row = _get_spec_or_404(session, project.id, slug, epic_id)
    all_rows = list(
        session.exec(
            select(SpecLedgerRow)
            .where(SpecLedgerRow.project_id == project.id)
            .order_by(col(SpecLedgerRow.spec_id))
        ).all()
    )
    _, ready_rows = _compute_epic_progress(epic_row, all_rows, now=datetime.now(UTC))
    return EpicNextResponse(epic_id=epic_id, ready=ready_rows)


# ==============================================================================
# Agent Orientation Context
# ==============================================================================


@router.get("/context", response_model=ContextResponse)
def get_project_context(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
    spec_id: str | None = Query(default=None),
) -> ContextResponse:
    """Return active specs, active leases, optional focus spec/epic/upstream context."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    now = datetime.now(UTC)
    all_rows = list(
        session.exec(
            select(SpecLedgerRow)
            .where(SpecLedgerRow.project_id == project.id)
            .order_by(col(SpecLedgerRow.spec_id))
        ).all()
    )
    by_id = {r.spec_id: r for r in all_rows}

    active_specs = [
        to_roadmap_view(r, now=now) for r in all_rows if _status_category(r.status) == "active"
    ]
    regressed_specs = [to_roadmap_view(r, now=now) for r in all_rows if r.health == "regressed"]
    active_leases = [
        ClaimView(
            spec_id=r.spec_id,
            claimed_by=r.claimed_by,
            lease_expires_at=r.lease_expires_at,
            active=True,
        )
        for r in all_rows
        if is_lease_active(r, now=now)
    ]

    focus_view: RoadmapRowView | None = None
    parent_epic_view: EpicProgressView | None = None
    upstream_views: list[RoadmapRowView] = []
    active_siblings: list[RoadmapRowView] = []
    proj_settings = _get_or_create_project_settings(session, project.id)
    constitution_hash: str | None = proj_settings.active_constitution_hash

    for r in all_rows:
        if r.constitution_hash and constitution_hash is None:
            constitution_hash = r.constitution_hash

    if spec_id:
        focus = by_id.get(spec_id)
        if focus is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Spec '{spec_id}' not found in project '{slug}'.",
            )
        focus_view = to_roadmap_view(focus, now=now)
        if focus.constitution_hash:
            constitution_hash = focus.constitution_hash
        for dep_id in parse_json_list(focus.depends_on_json):
            if dep_id in by_id:
                upstream_views.append(to_roadmap_view(by_id[dep_id], now=now))
        if focus.epic_id and focus.epic_id in by_id:
            parent_epic_view, _ = _compute_epic_progress(by_id[focus.epic_id], all_rows, now=now)
            active_siblings = [
                to_roadmap_view(r, now=now)
                for r in all_rows
                if r.epic_id == focus.epic_id
                and r.spec_id != focus.spec_id
                and _status_category(r.status) == "active"
            ]

    decision_rows = list(
        session.exec(
            select(DecisionLedgerRow)
            .where(
                DecisionLedgerRow.project_id == project.id,
                DecisionLedgerRow.status == "active",
            )
            .order_by(col(DecisionLedgerRow.decision_id))
        ).all()
    )
    active_decision_views = [
        DecisionLedgerView(
            decision_id=d.decision_id,
            status=d.status,
            choice=d.choice,
            rejected=parse_json_list(d.rejected_json),
            reason=d.reason,
            scope=parse_json_list(d.scope_json),
            specs=parse_json_list(d.specs_json),
            version=d.version,
            authors=parse_json_list(d.authors_json),
            superseded_by=d.superseded_by,
            source=d.source,
            file_path=d.file_path,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )
        for d in decision_rows
    ]

    if focus_view is not None:
        focus_link_rows = list(
            session.exec(
                select(SpecLink)
                .where(
                    SpecLink.project_id == project.id,
                    SpecLink.spec_id == focus_view.spec_id,
                )
                .order_by(SpecLink.created_at, SpecLink.id)  # type: ignore[arg-type]
            ).all()
        )
        focus_view = focus_view.model_copy(
            update={
                "links": [
                    {
                        "id": lnk.id,
                        "provider": lnk.provider,
                        "kind": lnk.kind,
                        "ref": lnk.ref,
                        "url": lnk.url,
                        "title": lnk.title,
                        "relation": lnk.relation,
                    }
                    for lnk in focus_link_rows
                ]
            }
        )

    lesson_rows = list(
        session.exec(
            select(LessonLedgerRow)
            .where(
                LessonLedgerRow.project_id == project.id,
                LessonLedgerRow.status == "active",
            )
            .order_by(LessonLedgerRow.lesson_id)
        ).all()
    )
    active_lesson_views = [
        LessonLedgerView(
            lesson_id=item.lesson_id,
            title=item.title,
            status=item.status,
            severity=item.severity,
            source_spec=item.source_spec,
            scope=parse_json_list(item.scope_json),
            tags=parse_json_list(item.tags_json),
            error_signature=item.error_signature,
            promoted_to=item.promoted_to,
            version=item.version,
            authors=parse_json_list(item.authors_json),
            file_path=item.file_path,
            org_wide=bool(item.org_wide),
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
        for item in lesson_rows
    ]

    return ContextResponse(
        project_slug=project.slug,
        project_name=project.name,
        active_specs=active_specs,
        active_leases=active_leases,
        regressed_specs=regressed_specs,
        active_decisions=active_decision_views,
        active_lessons=active_lesson_views,
        focus_spec=focus_view,
        parent_epic=parent_epic_view,
        upstream_dependencies=upstream_views,
        active_siblings=active_siblings,
        constitution_hash=constitution_hash,
    )


# ==============================================================================
# Typed Server-Sent Events (`GET /events`)
# ==============================================================================


@router.get("/events")
async def stream_events(
    slug: str,
    request: Request,
    replay: int = Query(default=10, ge=0, le=50),
    max_events: int | None = Query(default=None, ge=1, le=100),
) -> StreamingResponse:
    """Stream typed Server-Sent Events (SSE) for a project's coordination mutations."""
    # Release the DB connection before StreamingResponse starts so idle-in-transaction
    # connections are never held across long-lived SSE streams (BUG-0018).
    with Session(get_db_engine()) as session:
        project_slug = resolve_board_read_project(request, session, slug).slug
    bus = get_event_bus()

    async def _event_generator() -> AsyncIterator[str]:
        sent = 0
        if replay > 0:
            for item in bus.recent(project_slug, limit=replay):
                yield f"event: {item.event}\ndata: {item.model_dump_json()}\n\n"
                sent += 1
                if max_events is not None and sent >= max_events:
                    return

        if max_events is not None and sent >= max_events:
            return

        queue = bus.subscribe(project_slug)
        try:
            while not bus.is_shutting_down:
                try:
                    queued_item = await asyncio.wait_for(queue.get(), timeout=15.0)
                    if queued_item is None:
                        return
                    yield f"event: {queued_item.event}\ndata: {queued_item.model_dump_json()}\n\n"
                    sent += 1
                    if max_events is not None and sent >= max_events:
                        return
                except TimeoutError:
                    if bus.is_shutting_down or await request.is_disconnected():
                        return
                    yield ": keep-alive\n\n"
        except asyncio.CancelledError:
            return
        finally:
            bus.unsubscribe(project_slug, queue)

    return StreamingResponse(_event_generator(), media_type="text/event-stream")


# ==============================================================================
# Live Test Run Activity (`POST /tests/start`, `POST /tests/finish`) (000142)
# ==============================================================================


@router.post("/tests/start", response_model=ActiveTestRunView)
def start_test_run(
    slug: str,
    payload: StartTestRunRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> ActiveTestRunView:
    """Register an active per-user test run for Live Spec Board spinner visibility."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    effective_mode: TestRunMode
    target_ids = list(dict.fromkeys(payload.target_spec_ids))

    if payload.mode == "auto":
        regressed_rows = session.exec(
            select(SpecLedgerRow).where(
                SpecLedgerRow.project_id == project.id,
                SpecLedgerRow.health == "regressed",
            )
        ).all()
        regressed_ids = [r.spec_id for r in regressed_rows]
        if regressed_ids or target_ids:
            effective_mode = "regression"
            if not target_ids:
                target_ids = regressed_ids
        else:
            effective_mode = "standard"
    else:
        effective_mode = payload.mode

    active = get_active_test_run_registry().start(
        project.slug,
        actor=principal.username,
        run_id=payload.run_id,
        runner=payload.runner,
        branch=payload.branch,
        commit_sha=payload.commit_sha,
        mode=effective_mode,
        target_spec_ids=target_ids,
        ttl_seconds=payload.ttl_seconds,
    )
    get_event_bus().publish(
        event="tests.started",
        project_slug=project.slug,
        actor=principal.username,
        data={
            "run_id": active.run_id,
            "runner": active.runner,
            "branch": active.branch,
            "mode": active.mode,
            "target_spec_ids": active.target_spec_ids,
        },
    )
    return ActiveTestRunView(
        run_id=active.run_id,
        actor=active.actor,
        runner=active.runner,
        branch=active.branch,
        commit_sha=active.commit_sha,
        mode=active.mode,
        target_spec_ids=active.target_spec_ids,
        started_at=active.started_at,
        expires_at=active.expires_at,
    )


@router.post("/tests/finish", response_model=FinishTestRunResponse)
def finish_test_run(
    slug: str,
    payload: FinishTestRunRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> FinishTestRunResponse:
    """Explicitly clear an active per-user test run (e.g. runner crash/abort)."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    cleared = get_active_test_run_registry().finish(
        project.slug,
        run_id=payload.run_id,
        actor=principal.username,
        runner=payload.runner,
        branch=payload.branch,
    )
    cleared_ids = [item.run_id for item in cleared]
    if cleared_ids:
        get_event_bus().publish(
            event="tests.finished",
            project_slug=project.slug,
            actor=principal.username,
            data={"cleared_run_ids": cleared_ids},
        )
    return FinishTestRunResponse(project_slug=project.slug, cleared_run_ids=cleared_ids)


# ==============================================================================
# CI JUnit Regression Attribution (`POST /tests/ingest`)
# ==============================================================================


@router.post("/tests/ingest", response_model=IngestTestsResponse)
def ingest_test_results(
    slug: str,
    payload: IngestTestsRequest,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
) -> IngestTestsResponse:
    """Ingest CI JUnit attribution results, update live spec health, and emit regression alerts."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    now = datetime.now(UTC)

    updated_count = 0
    regressed_ids: list[str] = []
    healthy_ids: list[str] = []
    pending_events: list[dict[str, Any]] = []

    for item in payload.results:
        row = session.exec(
            select(SpecLedgerRow).where(
                SpecLedgerRow.project_id == project.id,
                SpecLedgerRow.spec_id == item.spec_id,
            )
        ).first()
        if row is None:
            continue

        result_str = "fail" if item.failed_count > 0 else "pass"
        run = SpecTestRun(
            id=new_id("trn"),
            project_id=project.id,
            spec_id=item.spec_id,
            result=result_str,
            content_hash=row.content_hash,
            commit_sha=payload.commit_sha,
            executed_count=item.executed_count,
            failed_count=item.failed_count,
            actor_id=principal.id,
            created_at=now,
        )
        row.test_status = result_str
        row.updated_at = now

        if item.failed_count > 0:
            row.health = "regressed"
            row.last_regression_commit = payload.commit_sha
            row.last_regression_branch = payload.branch
            row.last_regression_test = item.failed_tests[0] if item.failed_tests else None
            regressed_ids.append(item.spec_id)
            pending_events.append(
                {
                    "event": "spec.regressed",
                    "project_slug": project.slug,
                    "spec_id": item.spec_id,
                    "actor": principal.username,
                    "next_action": f"Investigate failing test on branch '{payload.branch or 'unknown'}'",
                    "data": {
                        "commit_sha": payload.commit_sha,
                        "branch": payload.branch,
                        "failed_count": item.failed_count,
                        "failed_tests": item.failed_tests,
                    },
                }
            )
        elif item.executed_count > 0:
            was_regressed = row.health == "regressed"
            row.health = "healthy"
            healthy_ids.append(item.spec_id)
            if was_regressed:
                pending_events.append(
                    {
                        "event": "spec.recovered",
                        "project_slug": project.slug,
                        "spec_id": item.spec_id,
                        "actor": principal.username,
                        "next_action": "Spec tests are green again",
                        "data": {
                            "commit_sha": payload.commit_sha,
                            "branch": payload.branch,
                            "executed_count": item.executed_count,
                        },
                    }
                )

        session.add(run)
        session.add(row)
        updated_count += 1

    # Commit strictly before publishing SSE events so Live Spec Board refreshes
    # triggered by `spec.regressed` / `spec.recovered` always read committed health (HF-0027).
    session.commit()

    # Clear any matching active test run for this actor/run_id (000142)
    cleared_runs = get_active_test_run_registry().finish(
        project.slug,
        run_id=payload.run_id,
        actor=principal.username,
        branch=payload.branch,
    )
    if cleared_runs:
        get_event_bus().publish(
            event="tests.finished",
            project_slug=project.slug,
            actor=principal.username,
            data={"cleared_run_ids": [r.run_id for r in cleared_runs]},
        )

    # Batch high-volume regression/recovery bursts before publishing to SSE & webhooks
    # so bulk test runs do not flood subscribers or evict the 50-event replay buffer (000139).
    raw_events = [
        IncubatorEvent(
            event=str(ev_kwargs["event"]),
            project_slug=str(ev_kwargs["project_slug"]),
            spec_id=ev_kwargs.get("spec_id"),
            actor=str(ev_kwargs.get("actor", "system")),
            next_action=ev_kwargs.get("next_action"),
            data=dict(ev_kwargs.get("data") or {}),
            timestamp=now,
        )
        for ev_kwargs in pending_events
    ]
    batched_events = batch_webhook_events(
        raw_events,
        threshold=get_settings().webhook_batch_threshold,
    )
    published_events = [
        get_event_bus().publish(
            event=ev.event,
            project_slug=ev.project_slug,
            spec_id=ev.spec_id,
            actor=ev.actor,
            next_action=ev.next_action,
            data=ev.data,
        )
        for ev in batched_events
    ]
    for ev in published_events:
        schedule_webhook_dispatch(background_tasks, session, project.id, ev)

    return IngestTestsResponse(
        project_slug=project.slug,
        specs_updated=updated_count,
        regressed_spec_ids=regressed_ids,
        healthy_spec_ids=healthy_ids,
    )


# ==============================================================================
# Filtered Actionable Webhooks (`/webhooks`)
# ==============================================================================


def _to_webhook_view(row: ProjectWebhook) -> WebhookView:
    return WebhookView(
        id=row.id,
        project_id=row.project_id,
        url=row.url,
        events=parse_json_list(row.events_json),
        payload_format=row.payload_format,
        has_template=bool(row.payload_template),
        has_secret=bool(row.secret),
        is_active=row.is_active,
        created_at=row.created_at,
    )


def _to_delivery_view(row: WebhookDelivery) -> WebhookDeliveryView:
    return WebhookDeliveryView(
        id=row.id,
        webhook_id=row.webhook_id,
        project_id=row.project_id,
        event=row.event,
        spec_id=row.spec_id,
        status_code=row.status_code,
        success=row.success,
        latency_ms=row.latency_ms,
        attempts=row.attempts,
        error=row.error,
        delivered_at=row.delivered_at,
    )


def _get_webhook_or_404(
    session: SessionDep,
    project_id: str,
    slug: str,
    webhook_id: str,
) -> ProjectWebhook:
    hook = session.exec(
        select(ProjectWebhook).where(
            ProjectWebhook.project_id == project_id,
            ProjectWebhook.id == webhook_id,
        )
    ).first()
    if hook is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Webhook '{webhook_id}' not found in project '{slug}'.",
        )
    return hook


@router.post("/webhooks", response_model=WebhookView, status_code=status.HTTP_201_CREATED)
def create_webhook(
    slug: str,
    payload: WebhookCreateRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> WebhookView:
    """Register a project-scoped filtered webhook endpoint."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")
    try:
        validated_url = validate_webhook_url(payload.url)
        validated_template = (
            validate_webhook_template(payload.payload_template)
            if payload.payload_template is not None
            else None
        )
    except WebhookValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    hook = ProjectWebhook(
        id=new_id("whk"),
        project_id=project.id,
        url=validated_url,
        events_json=json.dumps(payload.events),
        payload_format=payload.payload_format,
        payload_template=validated_template,
        secret=payload.secret,
        is_active=True,
        created_at=datetime.now(UTC),
    )
    session.add(hook)
    session.commit()
    session.refresh(hook)
    return _to_webhook_view(hook)


@router.get("/webhooks", response_model=list[WebhookView])
def list_webhooks(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[WebhookView]:
    """List registered webhooks for a project (secrets are never returned)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    rows = session.exec(
        select(ProjectWebhook)
        .where(ProjectWebhook.project_id == project.id)
        .order_by(col(ProjectWebhook.created_at))
    ).all()
    return [_to_webhook_view(r) for r in rows]


@router.patch("/webhooks/{webhook_id}", response_model=WebhookView)
def update_webhook(
    slug: str,
    webhook_id: str,
    payload: WebhookUpdateRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> WebhookView:
    """Update a webhook's active state, event filters, or payload format."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")
    hook = _get_webhook_or_404(session, project.id, slug, webhook_id)
    if payload.events is not None:
        hook.events_json = json.dumps(payload.events)
    if payload.payload_format is not None:
        hook.payload_format = payload.payload_format
    if payload.clear_template:
        hook.payload_template = None
    elif payload.payload_template is not None:
        try:
            hook.payload_template = validate_webhook_template(payload.payload_template)
        except WebhookValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
    if payload.is_active is not None:
        hook.is_active = payload.is_active
    session.add(hook)
    session.commit()
    session.refresh(hook)
    return _to_webhook_view(hook)


@router.post("/webhooks/{webhook_id}/test", response_model=WebhookDeliveryView)
def test_webhook(
    slug: str,
    webhook_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> WebhookDeliveryView:
    """Send a synchronous signed `webhook.ping` delivery and return the result."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")
    hook = _get_webhook_or_404(session, project.id, slug, webhook_id)
    ev = get_event_bus().publish(
        event="webhook.ping",
        project_slug=project.slug,
        actor=principal.username,
        next_action="Webhook connectivity verified",
        data={"webhook_id": hook.id},
    )
    delivery = deliver_single_webhook(session, hook, ev, max_retries=0)
    return _to_delivery_view(delivery)


@router.get("/webhooks/{webhook_id}/deliveries", response_model=list[WebhookDeliveryView])
def list_webhook_deliveries(
    slug: str,
    webhook_id: str,
    session: SessionDep,
    principal: PrincipalDep,
    limit: int = Query(default=20, ge=1, le=50),
) -> list[WebhookDeliveryView]:
    """List recent delivery audit records for a webhook (newest first)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    _get_webhook_or_404(session, project.id, slug, webhook_id)
    rows = session.exec(
        select(WebhookDelivery)
        .where(
            WebhookDelivery.project_id == project.id,
            WebhookDelivery.webhook_id == webhook_id,
        )
        .order_by(col(WebhookDelivery.delivered_at).desc(), col(WebhookDelivery.id).desc())
        .limit(limit)
    ).all()
    return [_to_delivery_view(r) for r in rows]


@router.delete("/webhooks/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_webhook(
    slug: str,
    webhook_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> None:
    """Delete a registered webhook from a project."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")
    hook = _get_webhook_or_404(session, project.id, slug, webhook_id)
    session.delete(hook)
    session.commit()


class RoadmapSummaryNotifyRequest(BaseModel):
    audience: str = "stakeholders"
    mode: str = "chronological"
    date_from: str | None = None
    date_to: str | None = None
    epic_filter: str | None = None
    status_filter: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    highlights: list[dict[str, Any]] = Field(default_factory=list)
    overflow_count: int = 0
    versions: list[str] = Field(default_factory=list)
    webhook_id: str | None = None


class RoadmapSummaryNotifyResponse(BaseModel):
    event: str
    delivered: int
    targeted_webhook_id: str | None = None


@router.post("/roadmap/summarize/notify", response_model=RoadmapSummaryNotifyResponse)
def notify_roadmap_summary(
    slug: str,
    payload: RoadmapSummaryNotifyRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> RoadmapSummaryNotifyResponse:
    """Dispatch a `roadmap.summarized` webhook event (fan-out or targeted `webhook_id`)."""
    from spechatch.incubator.notifier import dispatch_webhooks
    from spechatch.roadmap_notify import ROADMAP_SUMMARIZED_EVENT

    project = assert_project_access(session, principal, slug, min_role="developer")
    event_data = payload.model_dump(mode="json", exclude={"webhook_id"})
    ev = get_event_bus().publish(
        event=ROADMAP_SUMMARIZED_EVENT,
        project_slug=project.slug,
        actor=principal.username,
        data=event_data,
    )

    if payload.webhook_id:
        hook = _get_webhook_or_404(session, project.id, slug, payload.webhook_id)
        if not hook.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Webhook '{payload.webhook_id}' is inactive.",
            )
        delivery = deliver_single_webhook(session, hook, ev)
        return RoadmapSummaryNotifyResponse(
            event=ROADMAP_SUMMARIZED_EVENT,
            delivered=1 if delivery.success else 0,
            targeted_webhook_id=hook.id,
        )

    delivered = dispatch_webhooks(session, project.id, ev)
    return RoadmapSummaryNotifyResponse(
        event=ROADMAP_SUMMARIZED_EVENT,
        delivered=delivered,
        targeted_webhook_id=None,
    )


# ==============================================================================
# DB-Backed Project Governance Settings (`/settings`)
# ==============================================================================


def _get_or_create_project_settings(session: SessionDep, project_id: str) -> ProjectSettings:
    row = session.get(ProjectSettings, project_id)
    if row is None:
        row = ProjectSettings(project_id=project_id, updated_at=datetime.now(UTC))
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def _to_project_settings_view(row: ProjectSettings) -> ProjectSettingsView:
    mode: Literal["strict", "advisory"] = (
        "advisory" if row.enforcement_mode == "advisory" else "strict"
    )
    return ProjectSettingsView(
        project_id=row.project_id,
        enforcement_mode=mode,
        require_human_approval=row.require_human_approval,
        required_approval_phases=parse_json_list(row.required_approval_phases_json),
        require_tests_for_complete=row.require_tests_for_complete,
        default_lease_ttl_seconds=row.default_lease_ttl_seconds,
        max_lease_ttl_seconds=row.max_lease_ttl_seconds,
        active_constitution_hash=row.active_constitution_hash,
        updated_at=row.updated_at,
    )


@router.get("/settings", response_model=ProjectSettingsView)
def get_project_settings(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> ProjectSettingsView:
    """Return DB-authoritative governance settings for a project (`viewer+`)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    row = _get_or_create_project_settings(session, project.id)
    return _to_project_settings_view(row)


@router.patch("/settings", response_model=ProjectSettingsView)
def update_project_settings(
    slug: str,
    payload: ProjectSettingsUpdateRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> ProjectSettingsView:
    """Update DB-authoritative governance settings for a project (`owner` or `superuser` only)."""
    project = assert_project_access(session, principal, slug, min_role="owner")
    row = _get_or_create_project_settings(session, project.id)

    new_default_ttl = (
        payload.default_lease_ttl_seconds
        if payload.default_lease_ttl_seconds is not None
        else row.default_lease_ttl_seconds
    )
    new_max_ttl = (
        payload.max_lease_ttl_seconds
        if payload.max_lease_ttl_seconds is not None
        else row.max_lease_ttl_seconds
    )
    if new_default_ttl > new_max_ttl:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="default_lease_ttl_seconds cannot exceed max_lease_ttl_seconds.",
        )

    if payload.enforcement_mode is not None:
        row.enforcement_mode = payload.enforcement_mode
    if payload.require_human_approval is not None:
        row.require_human_approval = payload.require_human_approval
    if payload.required_approval_phases is not None:
        row.required_approval_phases_json = json.dumps(list(payload.required_approval_phases))
    if payload.require_tests_for_complete is not None:
        row.require_tests_for_complete = payload.require_tests_for_complete
    row.default_lease_ttl_seconds = new_default_ttl
    row.max_lease_ttl_seconds = new_max_ttl
    if payload.active_constitution_hash is not None:
        row.active_constitution_hash = payload.active_constitution_hash
    row.updated_at = datetime.now(UTC)

    session.add(row)
    session.commit()
    session.refresh(row)
    return _to_project_settings_view(row)
