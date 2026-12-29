"""Multi-project incubator ledger REST routes (atomic IDs, roadmap, tests, abandon, bootstrap)."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, status
from pydantic import BaseModel
from pydantic import Field as PydanticField
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from spechatch.changelog import parse_semver_key
from spechatch.incubator.crypto import new_id
from spechatch.incubator.dependencies import (
    PrincipalDep,
    SessionDep,
    assert_project_access,
)
from spechatch.incubator.events import get_event_bus
from spechatch.incubator.models import (
    AllocateDecisionRequest,
    AllocateDecisionResponse,
    AllocateIdRequest,
    AllocateIdResponse,
    BootstrapRequest,
    BootstrapResponse,
    BumpVersionRequest,
    BumpVersionResponse,
    DecisionLedgerRow,
    DecisionLedgerView,
    IdempotencyRecord,
    LessonLedgerRow,
    LessonLedgerView,
    Project,
    ProjectVersionView,
    RecordTestRequest,
    RoadmapRowView,
    SpecApproval,
    SpecCounter,
    SpecLedgerRow,
    SpecRevision,
    SpecTestRun,
    SyncDecisionsRequest,
    SyncDecisionsResponse,
    SyncLessonItem,
    SyncLessonsRequest,
    SyncLessonsResponse,
    TestRunView,
    UpsertRoadmapRequest,
)
from spechatch.incubator.notifier import schedule_webhook_dispatch
from spechatch.incubator.routes_links import publish_spec_link_event, reconcile_spec_links
from spechatch.versioning import VersionError, compute_next_calver, compute_next_semver

router = APIRouter(prefix="/api/spechatch/v1/projects/{slug}", tags=["ledger"])

# Serializes counter reads/writes inside a process (critical for SQLite concurrency;
# PostgreSQL additionally enforces row-level locking via FOR UPDATE + unique constraints).
_ALLOCATION_LOCK = threading.Lock()


def parse_json_list(raw: str | None) -> list[str]:
    """Safely parse a JSON string list stored in SQLite/PostgreSQL TEXT columns."""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    except json.JSONDecodeError:
        pass
    return []


def is_lease_active(row: SpecLedgerRow, *, now: datetime | None = None) -> bool:
    """Return True if the spec row has a non-expired soft advisory lease."""
    if not row.claimed_by or row.lease_expires_at is None:
        return False
    current = now or datetime.now(UTC)
    exp = row.lease_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    return exp > current


def to_roadmap_view(row: SpecLedgerRow, *, now: datetime | None = None) -> RoadmapRowView:
    active_lease = is_lease_active(row, now=now)
    return RoadmapRowView(
        id=row.id,
        spec_id=row.spec_id,
        kind=row.kind,
        title=row.title,
        status=row.status,
        epic_id=row.epic_id,
        estimate=row.estimate,
        depends_on=parse_json_list(row.depends_on_json),
        version=row.version,
        owner=row.owner,
        content_hash=row.content_hash,
        constitution_hash=row.constitution_hash,
        rev=row.rev,
        claimed_by=row.claimed_by if active_lease else None,
        lease_expires_at=row.lease_expires_at if active_lease else None,
        tasks_done=row.tasks_done,
        tasks_total=row.tasks_total,
        test_status=row.test_status,
        test_content_hash=row.test_content_hash,
        health=row.health,
        last_regression_commit=row.last_regression_commit,
        last_regression_branch=row.last_regression_branch,
        last_regression_test=row.last_regression_test,
        closed_reason=row.closed_reason,
        abandoned_at=row.abandoned_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _assert_acyclic_dependencies(
    session: SessionDep,
    project_id: str,
    spec_id: str,
    new_deps: list[str],
) -> None:
    """Reject self-dependencies or cycles in the project's `depends_on` DAG."""
    if spec_id in new_deps:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Dependency cycle detected: spec '{spec_id}' cannot depend on itself.",
        )
    if not new_deps:
        return

    rows = session.exec(select(SpecLedgerRow).where(SpecLedgerRow.project_id == project_id)).all()
    graph: dict[str, list[str]] = {r.spec_id: parse_json_list(r.depends_on_json) for r in rows}
    graph[spec_id] = list(new_deps)

    visited: set[str] = set()
    stack: list[str] = list(new_deps)
    while stack:
        current = stack.pop()
        if current == spec_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Dependency cycle detected involving spec '{spec_id}'.",
            )
        if current in visited:
            continue
        visited.add(current)
        stack.extend(graph.get(current, ()))


def _parse_counter_numeric(spec_id: str, prefix: str) -> int | None:
    """Extract the numeric counter suffix from `spec_id` if it matches `prefix`."""
    if prefix:
        if not spec_id.startswith(prefix):
            return None
        suffix = spec_id[len(prefix) :]
    else:
        suffix = spec_id
    if not suffix or not suffix.isdigit():
        return None
    return int(suffix)


def _max_ledger_counter_value(session: SessionDep, project_id: str, prefix: str) -> int | None:
    """Return the highest numeric ID currently stored in `SpecLedgerRow` for `(project_id, prefix)`."""
    rows = session.exec(
        select(SpecLedgerRow.spec_id).where(SpecLedgerRow.project_id == project_id)
    ).all()
    highest: int | None = None
    for spec_id in rows:
        num = _parse_counter_numeric(spec_id, prefix)
        if num is not None and (highest is None or num > highest):
            highest = num
    return highest


def _advance_matching_counters(
    session: SessionDep,
    project_id: str,
    spec_id: str,
    now: datetime,
) -> None:
    """Advance any `SpecCounter` whose prefix matches `spec_id` past its numeric value."""
    counters = session.exec(select(SpecCounter).where(SpecCounter.project_id == project_id)).all()
    for counter in counters:
        num = _parse_counter_numeric(spec_id, counter.prefix)
        if num is None:
            continue
        min_next = num + counter.step
        if counter.next_value < min_next:
            counter.next_value = min_next
            counter.updated_at = now
            session.add(counter)


def _upsert_roadmap_row(
    session: SessionDep,
    project_id: str,
    payload: UpsertRoadmapRequest,
    default_owner: str,
) -> SpecLedgerRow:
    _assert_acyclic_dependencies(session, project_id, payload.spec_id, payload.depends_on)
    now = datetime.now(UTC)

    def _to_utc(dt: datetime) -> datetime:
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)

    row = session.exec(
        select(SpecLedgerRow).where(
            SpecLedgerRow.project_id == project_id,
            SpecLedgerRow.spec_id == payload.spec_id,
        )
    ).first()

    deps_json = json.dumps(payload.depends_on)
    if row is None:
        row = SpecLedgerRow(
            id=new_id("spc"),
            project_id=project_id,
            spec_id=payload.spec_id,
            kind=payload.kind,
            title=payload.title,
            status=payload.status,
            epic_id=payload.epic_id,
            estimate=payload.estimate,
            depends_on_json=deps_json,
            version=payload.version,
            owner=payload.owner or default_owner,
            content_hash=payload.content_hash,
            constitution_hash=payload.constitution_hash,
            tasks_done=payload.tasks_done,
            tasks_total=payload.tasks_total,
            closed_reason=payload.closed_reason,
            created_at=_to_utc(payload.created_at) if payload.created_at is not None else now,
            updated_at=_to_utc(payload.updated_at) if payload.updated_at is not None else now,
        )
    else:
        row.kind = payload.kind
        row.title = payload.title
        row.status = payload.status
        row.epic_id = payload.epic_id
        row.estimate = payload.estimate
        row.depends_on_json = deps_json
        row.version = payload.version
        row.closed_reason = payload.closed_reason
        if payload.owner is not None:
            row.owner = payload.owner
        elif row.owner in (None, "", "anonymous") and default_owner != "anonymous":
            row.owner = default_owner
        if payload.content_hash is not None:
            row.content_hash = payload.content_hash
        if payload.constitution_hash is not None:
            row.constitution_hash = payload.constitution_hash
        row.tasks_done = payload.tasks_done
        row.tasks_total = payload.tasks_total
        if payload.created_at is not None:
            row.created_at = _to_utc(payload.created_at)
        row.updated_at = _to_utc(payload.updated_at) if payload.updated_at is not None else now

    session.add(row)
    _advance_matching_counters(session, project_id, row.spec_id, now)
    return row


@router.post("/ids", response_model=AllocateIdResponse, status_code=status.HTTP_201_CREATED)
def allocate_id(
    slug: str,
    payload: AllocateIdRequest,
    session: SessionDep,
    principal: PrincipalDep,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> AllocateIdResponse:
    """Atomically allocate the next monotonic spec ID for `(project, counter_name)`."""
    if not idempotency_key or not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required 'Idempotency-Key' header.",
        )

    project = assert_project_access(session, principal, slug, min_role="developer")
    clean_key = idempotency_key.strip()

    with _ALLOCATION_LOCK:
        existing_idem = session.exec(
            select(IdempotencyRecord).where(
                IdempotencyRecord.project_id == project.id,
                IdempotencyRecord.idempotency_key == clean_key,
            )
        ).first()
        if existing_idem is not None:
            existing_num = _parse_counter_numeric(existing_idem.allocated_id, payload.prefix)
            if existing_num is None or existing_num >= payload.start:
                return AllocateIdResponse(
                    id=existing_idem.allocated_id,
                    counter_name=existing_idem.counter_name,
                    reused=True,
                )

        stmt = select(SpecCounter).where(
            SpecCounter.project_id == project.id,
            SpecCounter.counter_name == payload.counter_name,
        )
        bind = session.get_bind()
        if bind is not None and bind.dialect.name in {"postgresql", "mysql"}:
            stmt = stmt.with_for_update()

        counter = session.exec(stmt).first()
        now = datetime.now(UTC)

        effective_prefix = payload.prefix
        effective_step = payload.step
        max_ledger = _max_ledger_counter_value(session, project.id, effective_prefix)
        ledger_floor = (max_ledger + effective_step) if max_ledger is not None else payload.start

        if counter is None:
            issued_num = max(payload.start, ledger_floor)
            counter = SpecCounter(
                id=new_id("cnt"),
                project_id=project.id,
                counter_name=payload.counter_name,
                prefix=payload.prefix,
                next_value=issued_num + payload.step,
                pad=payload.pad,
                step=payload.step,
                updated_at=now,
            )
        else:
            prefix_changed = counter.prefix != payload.prefix
            counter.prefix = payload.prefix
            counter.pad = payload.pad
            counter.step = payload.step
            if prefix_changed:
                issued_num = max(payload.start, ledger_floor)
            else:
                issued_num = max(counter.next_value, payload.start, ledger_floor)
            counter.next_value = issued_num + counter.step
            counter.updated_at = now

        formatted_id = f"{counter.prefix}{issued_num:0{counter.pad}d}"

        session.add(counter)
        if existing_idem is not None:
            existing_idem.allocated_id = formatted_id
            existing_idem.created_at = now
            session.add(existing_idem)
        else:
            idem = IdempotencyRecord(
                id=new_id("idm"),
                project_id=project.id,
                idempotency_key=clean_key,
                counter_name=payload.counter_name,
                allocated_id=formatted_id,
                created_at=now,
            )
            session.add(idem)
        session.commit()

        return AllocateIdResponse(
            id=formatted_id,
            counter_name=payload.counter_name,
            reused=False,
        )


@router.post("/roadmap", response_model=RoadmapRowView)
def upsert_roadmap(
    slug: str,
    payload: UpsertRoadmapRequest,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
) -> RoadmapRowView:
    """Create or update a spec row in the project's live roadmap ledger."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    existing = session.exec(
        select(SpecLedgerRow).where(
            SpecLedgerRow.project_id == project.id,
            SpecLedgerRow.spec_id == payload.spec_id,
        )
    ).first()
    is_new = existing is None
    prev_status = existing.status if existing is not None else None
    prev_version = existing.version if existing is not None else None

    row = _upsert_roadmap_row(session, project.id, payload, default_owner=principal.username)
    linked_rows, unlinked_rows = (
        reconcile_spec_links(
            session,
            project.id,
            payload.spec_id,
            payload.links,
            actor=principal.username,
        )
        if payload.links is not None
        else ([], [])
    )
    session.commit()
    session.refresh(row)
    for lnk in linked_rows:
        publish_spec_link_event(
            session,
            background_tasks,
            project_id=project.id,
            project_slug=project.slug,
            event_name="spec.linked",
            link_id=lnk.id,
            spec_id=lnk.spec_id,
            provider=lnk.provider,
            kind=lnk.kind,
            ref=lnk.ref,
            url=lnk.url,
            relation=lnk.relation,
            link_title=lnk.title,
            actor=principal.username,
        )
    for lnk in unlinked_rows:
        publish_spec_link_event(
            session,
            background_tasks,
            project_id=project.id,
            project_slug=project.slug,
            event_name="spec.unlinked",
            link_id=lnk.id,
            spec_id=lnk.spec_id,
            provider=lnk.provider,
            kind=lnk.kind,
            ref=lnk.ref,
            url=lnk.url,
            relation=lnk.relation,
            link_title=lnk.title,
            actor=principal.username,
        )
    ev = get_event_bus().publish(
        event="roadmap.upserted",
        project_slug=project.slug,
        spec_id=row.spec_id,
        actor=principal.username,
        data={
            "title": row.title,
            "kind": row.kind,
            "status": row.status,
            "previous_status": prev_status,
            "version": row.version,
            "previous_version": prev_version,
            "tasks_done": row.tasks_done,
            "tasks_total": row.tasks_total,
        },
    )
    if is_new or prev_status != row.status or prev_version != row.version:
        schedule_webhook_dispatch(background_tasks, session, project.id, ev)
    return to_roadmap_view(row)


class BulkUpsertRoadmapRequest(BaseModel):
    """Request payload for `POST /projects/{slug}/roadmap/bulk`."""

    specs: list[UpsertRoadmapRequest] = PydanticField(default_factory=list)


class BulkUpsertRoadmapResponse(BaseModel):
    """Summary returned by `POST /projects/{slug}/roadmap/bulk`."""

    project_slug: str
    total: int
    created: int
    updated: int
    unchanged: int


def _assert_bulk_acyclic_dependencies(graph: dict[str, list[str]]) -> None:
    """Validate that `graph` contains no directed cycles in O(V + E) time."""
    # 0 = unvisited, 1 = visiting (on current recursion stack), 2 = visited
    state: dict[str, int] = {}
    for start in graph:
        if state.get(start, 0) != 0:
            continue
        stack: list[tuple[str, int]] = [(start, 0)]
        state[start] = 1
        while stack:
            node, idx = stack[-1]
            neighbors = graph.get(node, ())
            if idx < len(neighbors):
                stack[-1] = (node, idx + 1)
                nxt = neighbors[idx]
                nxt_state = state.get(nxt, 0)
                if nxt_state == 1:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Dependency cycle detected involving spec '{nxt}'.",
                    )
                if nxt_state == 0:
                    state[nxt] = 1
                    stack.append((nxt, 0))
            else:
                state[node] = 2
                stack.pop()


@router.post("/roadmap/bulk", response_model=BulkUpsertRoadmapResponse)
def bulk_upsert_roadmap(
    slug: str,
    payload: BulkUpsertRoadmapRequest,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
) -> BulkUpsertRoadmapResponse:
    """Bulk-upsert specs into the project's ledger in a single transaction, diff-skipping unchanged rows."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    if not payload.specs:
        return BulkUpsertRoadmapResponse(
            project_slug=project.slug,
            total=0,
            created=0,
            updated=0,
            unchanged=0,
        )

    # Deduplicate by spec_id (last-write-wins within the batch)
    deduped_map: dict[str, UpsertRoadmapRequest] = {}
    for item in payload.specs:
        deduped_map[item.spec_id] = item
    deduped = list(deduped_map.values())

    existing_rows = {
        r.spec_id: r
        for r in session.exec(
            select(SpecLedgerRow).where(SpecLedgerRow.project_id == project.id)
        ).all()
    }
    counters = list(
        session.exec(select(SpecCounter).where(SpecCounter.project_id == project.id)).all()
    )

    # Validate merged dependency graph once in memory before mutating anything
    merged_graph: dict[str, list[str]] = {
        sid: parse_json_list(r.depends_on_json) for sid, r in existing_rows.items()
    }
    for item in deduped:
        merged_graph[item.spec_id] = list(item.depends_on)
    _assert_bulk_acyclic_dependencies(merged_graph)

    now = datetime.now(UTC)

    def _to_utc(dt: datetime) -> datetime:
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)

    created = 0
    updated = 0
    unchanged = 0
    dirty_counters: set[str] = set()
    events_to_emit: list[tuple[SpecLedgerRow, bool, str | None, str | None]] = []
    link_events_to_emit: list[tuple[str, tuple[str, str, str, str, str, str, str, str | None]]] = []

    for item in deduped:
        deps_json = json.dumps(item.depends_on)
        row = existing_rows.get(item.spec_id)
        if row is None:
            row = SpecLedgerRow(
                id=new_id("spc"),
                project_id=project.id,
                spec_id=item.spec_id,
                kind=item.kind,
                title=item.title,
                status=item.status,
                epic_id=item.epic_id,
                estimate=item.estimate,
                depends_on_json=deps_json,
                version=item.version,
                owner=item.owner or principal.username,
                content_hash=item.content_hash,
                constitution_hash=item.constitution_hash,
                tasks_done=item.tasks_done,
                tasks_total=item.tasks_total,
                closed_reason=item.closed_reason,
                created_at=_to_utc(item.created_at) if item.created_at is not None else now,
                updated_at=_to_utc(item.updated_at) if item.updated_at is not None else now,
            )
            session.add(row)
            existing_rows[item.spec_id] = row
            created += 1
            events_to_emit.append((row, True, None, None))
        else:
            next_owner = row.owner
            if item.owner is not None:
                next_owner = item.owner
            elif row.owner in (None, "", "anonymous") and principal.username != "anonymous":
                next_owner = principal.username
            next_content_hash = (
                item.content_hash if item.content_hash is not None else row.content_hash
            )
            next_constitution_hash = (
                item.constitution_hash
                if item.constitution_hash is not None
                else row.constitution_hash
            )
            cur_created_at = _to_utc(row.created_at)
            cur_updated_at = _to_utc(row.updated_at)
            next_created_at = (
                _to_utc(item.created_at) if item.created_at is not None else cur_created_at
            )
            next_updated_at = (
                _to_utc(item.updated_at) if item.updated_at is not None else cur_updated_at
            )

            is_changed = (
                row.kind != item.kind
                or row.title != item.title
                or row.status != item.status
                or row.epic_id != item.epic_id
                or row.estimate != item.estimate
                or row.depends_on_json != deps_json
                or row.version != item.version
                or row.owner != next_owner
                or row.content_hash != next_content_hash
                or row.constitution_hash != next_constitution_hash
                or row.tasks_done != item.tasks_done
                or row.tasks_total != item.tasks_total
                or row.closed_reason != item.closed_reason
                or cur_created_at != next_created_at
                or cur_updated_at != next_updated_at
            )
            if not is_changed:
                unchanged += 1
            else:
                prev_status = row.status
                prev_version = row.version
                prev_estimate = row.estimate
                row.kind = item.kind
                row.title = item.title
                row.status = item.status
                row.epic_id = item.epic_id
                row.estimate = item.estimate
                row.depends_on_json = deps_json
                row.version = item.version
                row.owner = next_owner
                row.content_hash = next_content_hash
                row.constitution_hash = next_constitution_hash
                row.tasks_done = item.tasks_done
                row.tasks_total = item.tasks_total
                row.closed_reason = item.closed_reason
                row.created_at = next_created_at
                row.updated_at = _to_utc(item.updated_at) if item.updated_at is not None else now
                session.add(row)
                updated += 1
                if (
                    prev_status != row.status
                    or prev_version != row.version
                    or prev_estimate != row.estimate
                ):
                    events_to_emit.append((row, False, prev_status, prev_version))

        # Reconcile spec links atomically when explicitly provided on the row
        if item.links is not None:
            added_links, removed_links = reconcile_spec_links(
                session,
                project.id,
                item.spec_id,
                item.links,
                actor=principal.username,
            )
            for lnk in added_links:
                link_events_to_emit.append(
                    (
                        "spec.linked",
                        (
                            lnk.id,
                            lnk.spec_id,
                            lnk.provider,
                            lnk.kind,
                            lnk.ref,
                            lnk.url,
                            lnk.relation,
                            lnk.title,
                        ),
                    )
                )
            for lnk in removed_links:
                link_events_to_emit.append(
                    (
                        "spec.unlinked",
                        (
                            lnk.id,
                            lnk.spec_id,
                            lnk.provider,
                            lnk.kind,
                            lnk.ref,
                            lnk.url,
                            lnk.relation,
                            lnk.title,
                        ),
                    )
                )

        # Advance matching counters in memory
        for counter in counters:
            num = _parse_counter_numeric(item.spec_id, counter.prefix)
            if num is None:
                continue
            min_next = num + counter.step
            if counter.next_value < min_next:
                counter.next_value = min_next
                counter.updated_at = now
                dirty_counters.add(counter.id)

    for counter in counters:
        if counter.id in dirty_counters:
            session.add(counter)

    if created > 0 or updated > 0 or dirty_counters or link_events_to_emit:
        session.commit()

    for ev_row, is_new, ev_prev_status, ev_prev_version in events_to_emit:
        ev = get_event_bus().publish(
            event="roadmap.upserted",
            project_slug=project.slug,
            spec_id=ev_row.spec_id,
            actor=principal.username,
            data={
                "title": ev_row.title,
                "kind": ev_row.kind,
                "status": ev_row.status,
                "previous_status": ev_prev_status,
                "version": ev_row.version,
                "previous_version": ev_prev_version,
                "tasks_done": ev_row.tasks_done,
                "tasks_total": ev_row.tasks_total,
            },
        )
        if is_new or ev_prev_status != ev_row.status or ev_prev_version != ev_row.version:
            schedule_webhook_dispatch(background_tasks, session, project.id, ev)

    for ev_name, snap in link_events_to_emit:
        publish_spec_link_event(
            session,
            background_tasks,
            project_id=project.id,
            project_slug=project.slug,
            event_name=ev_name,
            link_id=snap[0],
            spec_id=snap[1],
            provider=snap[2],
            kind=snap[3],
            ref=snap[4],
            url=snap[5],
            relation=snap[6],
            link_title=snap[7],
            actor=principal.username,
        )

    return BulkUpsertRoadmapResponse(
        project_slug=project.slug,
        total=len(deduped),
        created=created,
        updated=updated,
        unchanged=unchanged,
    )


@router.get("/roadmap", response_model=list[RoadmapRowView])
def get_roadmap(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[RoadmapRowView]:
    """Return all specs in the project's ledger ordered by `(spec_id, kind)`."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    rows = session.exec(
        select(SpecLedgerRow)
        .where(SpecLedgerRow.project_id == project.id)
        .order_by(col(SpecLedgerRow.spec_id), col(SpecLedgerRow.kind))
    ).all()
    now = datetime.now(UTC)
    return [to_roadmap_view(r, now=now) for r in rows]


@router.post(
    "/specs/{spec_id}/tests",
    response_model=TestRunView,
    status_code=status.HTTP_201_CREATED,
)
def record_spec_test(
    slug: str,
    spec_id: str,
    payload: RecordTestRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> TestRunView:
    """Record a test run result bound to `content_hash` and update the spec ledger row."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    row = session.exec(
        select(SpecLedgerRow).where(
            SpecLedgerRow.project_id == project.id,
            SpecLedgerRow.spec_id == spec_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spec '{spec_id}' not found in project '{slug}'.",
        )

    now = datetime.now(UTC)
    run = SpecTestRun(
        id=new_id("trn"),
        project_id=project.id,
        spec_id=spec_id,
        result=payload.result,
        content_hash=payload.content_hash,
        commit_sha=payload.commit_sha,
        executed_count=payload.executed_count,
        failed_count=payload.failed_count,
        actor_id=principal.id,
        created_at=now,
    )
    row.test_status = payload.result
    row.test_content_hash = payload.content_hash
    row.updated_at = now

    session.add(run)
    session.add(row)
    session.commit()
    session.refresh(run)

    get_event_bus().publish(
        event="spec.tested",
        project_slug=project.slug,
        spec_id=spec_id,
        actor=principal.username,
        data={"result": run.result, "content_hash": run.content_hash},
    )

    return TestRunView(
        id=run.id,
        spec_id=run.spec_id,
        result=run.result,
        content_hash=run.content_hash,
        commit_sha=run.commit_sha,
        executed_count=run.executed_count,
        failed_count=run.failed_count,
        actor_id=run.actor_id,
        created_at=run.created_at,
    )


@router.post("/specs/{spec_id}/abandon", response_model=RoadmapRowView)
def abandon_spec(
    slug: str,
    spec_id: str,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
) -> RoadmapRowView:
    """Mark a spec as `abandoned` without ever reusing its allocated ID."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    row = session.exec(
        select(SpecLedgerRow).where(
            SpecLedgerRow.project_id == project.id,
            SpecLedgerRow.spec_id == spec_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spec '{spec_id}' not found in project '{slug}'.",
        )

    now = datetime.now(UTC)
    row.status = "abandoned"
    row.abandoned_at = now
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    ev = get_event_bus().publish(
        event="spec.abandoned",
        project_slug=project.slug,
        spec_id=spec_id,
        actor=principal.username,
        data={
            "title": row.title,
            "kind": row.kind,
            "status": row.status,
            "version": row.version,
        },
    )
    schedule_webhook_dispatch(background_tasks, session, project.id, ev)
    return to_roadmap_view(row)


@router.post("/bootstrap", response_model=BootstrapResponse)
def bootstrap_project(
    slug: str,
    payload: BootstrapRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> BootstrapResponse:
    """Idempotently seed counters and ledger rows from an existing repository's specs."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")
    now = datetime.now(UTC)
    counters_seeded = 0

    with _ALLOCATION_LOCK:
        for seed in payload.counters:
            counter = session.exec(
                select(SpecCounter).where(
                    SpecCounter.project_id == project.id,
                    SpecCounter.counter_name == seed.counter_name,
                )
            ).first()
            if counter is None:
                counter = SpecCounter(
                    id=new_id("cnt"),
                    project_id=project.id,
                    counter_name=seed.counter_name,
                    prefix=seed.prefix,
                    next_value=seed.next_value,
                    pad=seed.pad,
                    step=seed.step,
                    updated_at=now,
                )
            else:
                counter.next_value = max(counter.next_value, seed.next_value)
                counter.prefix = seed.prefix
                counter.pad = seed.pad
                counter.step = seed.step
                counter.updated_at = now
            session.add(counter)
            counters_seeded += 1

        for spec_req in payload.specs:
            _upsert_roadmap_row(session, project.id, spec_req, default_owner=principal.username)

        session.commit()

    return BootstrapResponse(
        project_slug=project.slug,
        counters_seeded=counters_seeded,
        specs_upserted=len(payload.specs),
    )


@router.get("/version", response_model=ProjectVersionView)
def get_project_version(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> ProjectVersionView:
    """Return the project's current centrally tracked version."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    return ProjectVersionView(
        project_slug=project.slug,
        current_version=project.current_version,
        updated_at=project.version_updated_at,
    )


@router.post("/version/bump", response_model=BumpVersionResponse)
def bump_project_version_endpoint(
    slug: str,
    payload: BumpVersionRequest,
    session: SessionDep,
    principal: PrincipalDep,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> BumpVersionResponse:
    """Atomically allocate and record the next monotonic project version."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None

    with _ALLOCATION_LOCK:
        if clean_key is not None:
            existing_idem = session.exec(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.project_id == project.id,
                    IdempotencyRecord.idempotency_key == clean_key,
                )
            ).first()
            if existing_idem is not None:
                return BumpVersionResponse(
                    project_slug=project.slug,
                    previous=project.current_version,
                    current=existing_idem.allocated_id,
                    scheme=payload.scheme,
                    reused=True,
                )

        stmt = select(Project).where(Project.id == project.id)
        bind = session.get_bind()
        if bind is not None and bind.dialect.name in {"postgresql", "mysql"}:
            stmt = stmt.with_for_update()
        locked_project = session.exec(stmt).first() or project

        stored_ver = locked_project.current_version
        local_ver = payload.local_version.strip() if payload.local_version else None

        if stored_ver and local_ver:
            if payload.scheme == "semver":
                base_ver = (
                    local_ver
                    if parse_semver_key(local_ver) > parse_semver_key(stored_ver)
                    else stored_ver
                )
            else:
                base_ver = stored_ver
        else:
            base_ver = stored_ver or local_ver or "0.0.0"

        try:
            if payload.scheme == "calver":
                if payload.target not in ("", "patch", "calver"):
                    next_ver = compute_next_semver(base_ver, payload.target)
                else:
                    next_ver = compute_next_calver(base_ver)
            else:
                next_ver = compute_next_semver(base_ver, payload.target, pre=payload.pre)
        except VersionError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        now = datetime.now(UTC)
        prev_ver = stored_ver or local_ver
        locked_project.current_version = next_ver
        locked_project.version_updated_at = now
        session.add(locked_project)

        if clean_key is not None:
            session.add(
                IdempotencyRecord(
                    id=new_id("idm"),
                    project_id=locked_project.id,
                    idempotency_key=clean_key,
                    counter_name="version",
                    allocated_id=next_ver,
                    created_at=now,
                )
            )

        session.commit()
        session.refresh(locked_project)

    ev = get_event_bus().publish(
        event="version.bumped",
        project_slug=locked_project.slug,
        spec_id=None,
        actor=principal.username,
        data={
            "title": f"Version {prev_ver} -> {next_ver}" if prev_ver else f"Version {next_ver}",
            "kind": payload.scheme,
            "status": next_ver,
            "previous_status": prev_ver,
            "version": next_ver,
            "previous": prev_ver,
            "current": next_ver,
            "scheme": payload.scheme,
            "target": payload.target,
        },
    )
    schedule_webhook_dispatch(background_tasks, session, locked_project.id, ev)

    return BumpVersionResponse(
        project_slug=locked_project.slug,
        previous=prev_ver,
        current=next_ver,
        scheme=payload.scheme,
        reused=False,
    )


class ReconcileCounterSpec(BaseModel):
    """Desired state of a single `SpecCounter` row derived from `spechatch.project.yml` + Git."""

    counter_name: str = PydanticField(min_length=1, max_length=64)
    prefix: str = ""
    pad: int = PydanticField(default=6, ge=1)
    step: int = PydanticField(default=1, ge=1)
    next_value: int = PydanticField(default=1, ge=1)


class ReconcileRequest(BaseModel):
    """Request payload for `POST /projects/{slug}/reconcile`."""

    valid_spec_ids: list[str] = PydanticField(default_factory=list)
    counters: list[ReconcileCounterSpec] = PydanticField(default_factory=list)
    dry_run: bool = False


class ReconcileResponse(BaseModel):
    """Summary of orphaned specs pruned and counters reconciled."""

    project_slug: str
    dry_run: bool
    pruned_spec_ids: list[str] = PydanticField(default_factory=list)
    counters_updated: list[str] = PydanticField(default_factory=list)


@router.post("/reconcile", response_model=ReconcileResponse)
def reconcile_project(
    slug: str,
    payload: ReconcileRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> ReconcileResponse:
    """Prune orphaned ledger rows and reconcile SpecCounter definitions to match Git."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")
    valid_set = {sid.strip() for sid in payload.valid_spec_ids if sid.strip()}

    with _ALLOCATION_LOCK:
        ledger_rows = list(
            session.exec(select(SpecLedgerRow).where(SpecLedgerRow.project_id == project.id)).all()
        )
        orphans = sorted(
            (row for row in ledger_rows if row.spec_id not in valid_set),
            key=lambda r: r.spec_id,
        )
        pruned_ids = [row.spec_id for row in orphans]

        existing_counters = {
            c.counter_name: c
            for c in session.exec(
                select(SpecCounter).where(SpecCounter.project_id == project.id)
            ).all()
        }
        counters_updated: list[str] = []
        now = datetime.now(UTC)

        for spec_cnt in payload.counters:
            cur = existing_counters.get(spec_cnt.counter_name)
            changed = (
                cur is None
                or cur.prefix != spec_cnt.prefix
                or cur.pad != spec_cnt.pad
                or cur.step != spec_cnt.step
                or cur.next_value != spec_cnt.next_value
            )
            if changed:
                counters_updated.append(spec_cnt.counter_name)
                if not payload.dry_run:
                    if cur is None:
                        session.add(
                            SpecCounter(
                                id=new_id("cnt"),
                                project_id=project.id,
                                counter_name=spec_cnt.counter_name,
                                prefix=spec_cnt.prefix,
                                next_value=spec_cnt.next_value,
                                pad=spec_cnt.pad,
                                step=spec_cnt.step,
                                updated_at=now,
                            )
                        )
                    else:
                        cur.prefix = spec_cnt.prefix
                        cur.pad = spec_cnt.pad
                        cur.step = spec_cnt.step
                        cur.next_value = spec_cnt.next_value
                        cur.updated_at = now
                        session.add(cur)

        if not payload.dry_run and pruned_ids:
            pruned_set = set(pruned_ids)
            for test_row in session.exec(
                select(SpecTestRun).where(
                    SpecTestRun.project_id == project.id,
                    col(SpecTestRun.spec_id).in_(pruned_set),
                )
            ).all():
                session.delete(test_row)
            for appr_row in session.exec(
                select(SpecApproval).where(
                    SpecApproval.project_id == project.id,
                    col(SpecApproval.spec_id).in_(pruned_set),
                )
            ).all():
                session.delete(appr_row)
            for rev_row in session.exec(
                select(SpecRevision).where(
                    SpecRevision.project_id == project.id,
                    col(SpecRevision.spec_id).in_(pruned_set),
                )
            ).all():
                session.delete(rev_row)
            for idem_row in session.exec(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.project_id == project.id,
                    col(IdempotencyRecord.allocated_id).in_(pruned_set),
                )
            ).all():
                session.delete(idem_row)
            for orphan in orphans:
                session.delete(orphan)

        if not payload.dry_run and (pruned_ids or counters_updated):
            session.commit()

    return ReconcileResponse(
        project_slug=project.slug,
        dry_run=payload.dry_run,
        pruned_spec_ids=pruned_ids,
        counters_updated=sorted(counters_updated),
    )


def _to_decision_view(row: DecisionLedgerRow) -> DecisionLedgerView:
    def _loads_list(raw: str) -> list[str]:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(x) for x in parsed]
        except json.JSONDecodeError:
            pass
        return []

    return DecisionLedgerView(
        decision_id=row.decision_id,
        status=row.status,
        choice=row.choice,
        rejected=_loads_list(row.rejected_json),
        reason=row.reason,
        scope=_loads_list(row.scope_json),
        specs=_loads_list(row.specs_json),
        version=row.version,
        authors=_loads_list(row.authors_json),
        superseded_by=row.superseded_by,
        source=row.source,
        file_path=row.file_path,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.post("/decisions/allocate", response_model=AllocateDecisionResponse)
def allocate_decision_id_route(
    slug: str,
    payload: AllocateDecisionRequest,
    session: SessionDep,
    principal: PrincipalDep,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> AllocateDecisionResponse:
    """Atomically allocate the next decision ID using `spec_counters` (`counter_name='decision'`)."""
    project = assert_project_access(session, principal, slug, min_role="member")
    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None

    with _ALLOCATION_LOCK:
        if clean_key is not None:
            existing_idem = session.exec(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.project_id == project.id,
                    IdempotencyRecord.idempotency_key == clean_key,
                    IdempotencyRecord.counter_name == "decision",
                )
            ).first()
            if existing_idem is not None:
                suffix = existing_idem.allocated_id[len(payload.prefix) :]
                val = int(suffix) if suffix.isdigit() else 0
                return AllocateDecisionResponse(
                    decision_id=existing_idem.allocated_id,
                    counter_value=val,
                    reused=True,
                )

        counter = session.exec(
            select(SpecCounter).where(
                SpecCounter.project_id == project.id,
                SpecCounter.counter_name == "decision",
            )
        ).first()
        now = datetime.now(UTC)
        floor_next = (
            payload.local_floor + payload.step if payload.local_floor > 0 else payload.start
        )
        if counter is None:
            allocated_num = max(payload.start, floor_next)
            counter = SpecCounter(
                id=new_id("cnt"),
                project_id=project.id,
                counter_name="decision",
                prefix=payload.prefix,
                pad=payload.pad,
                step=payload.step,
                next_value=allocated_num + payload.step,
                updated_at=now,
            )
            session.add(counter)
        else:
            allocated_num = max(counter.next_value, payload.start, floor_next)
            counter.prefix = payload.prefix
            counter.pad = payload.pad
            counter.step = payload.step
            counter.next_value = allocated_num + payload.step
            counter.updated_at = now
            session.add(counter)

        formatted_id = f"{payload.prefix}{allocated_num:0{payload.pad}d}"
        if clean_key is not None:
            session.add(
                IdempotencyRecord(
                    id=new_id("idm"),
                    project_id=project.id,
                    idempotency_key=clean_key,
                    counter_name="decision",
                    allocated_id=formatted_id,
                    created_at=now,
                )
            )
        session.commit()

    return AllocateDecisionResponse(
        decision_id=formatted_id,
        counter_value=allocated_num,
        reused=False,
    )


@router.post("/decisions/sync", response_model=SyncDecisionsResponse)
def sync_decisions_route(
    slug: str,
    payload: SyncDecisionsRequest,
    background_tasks: BackgroundTasks,
    session: SessionDep,
    principal: PrincipalDep,
) -> SyncDecisionsResponse:
    """Bulk upsert local decisions into the Incubator ledger and emit state-transition webhooks."""
    project = assert_project_access(session, principal, slug, min_role="member")
    created_count = 0
    updated_count = 0
    unchanged_count = 0
    events_to_emit: list[tuple[str, DecisionLedgerRow, str | None]] = []
    highest_num: int | None = None

    with _ALLOCATION_LOCK:
        existing_rows = {
            r.decision_id: r
            for r in session.exec(
                select(DecisionLedgerRow).where(DecisionLedgerRow.project_id == project.id)
            ).all()
        }
        now = datetime.now(UTC)

        for item in payload.decisions:
            if item.decision_id.startswith(payload.prefix):
                suffix = item.decision_id[len(payload.prefix) :]
                if suffix.isdigit():
                    num = int(suffix)
                    highest_num = num if highest_num is None else max(highest_num, num)

            rejected_json = json.dumps(item.rejected)
            scope_json = json.dumps(item.scope)
            specs_json = json.dumps(item.specs)
            authors_json = json.dumps(item.authors)

            existing = existing_rows.get(item.decision_id)
            if existing is None:
                row = DecisionLedgerRow(
                    id=new_id("dec"),
                    project_id=project.id,
                    decision_id=item.decision_id,
                    status=item.status,
                    choice=item.choice,
                    rejected_json=rejected_json,
                    reason=item.reason,
                    scope_json=scope_json,
                    specs_json=specs_json,
                    version=item.version,
                    authors_json=authors_json,
                    superseded_by=item.superseded_by,
                    source=item.source,
                    file_path=item.file_path,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
                existing_rows[item.decision_id] = row
                created_count += 1
                events_to_emit.append(("decision.created", row, None))
            else:
                changed = (
                    existing.status != item.status
                    or existing.choice != item.choice
                    or existing.rejected_json != rejected_json
                    or existing.reason != item.reason
                    or existing.scope_json != scope_json
                    or existing.specs_json != specs_json
                    or existing.version != item.version
                    or existing.authors_json != authors_json
                    or existing.superseded_by != item.superseded_by
                    or existing.source != item.source
                    or existing.file_path != item.file_path
                )
                if not changed:
                    unchanged_count += 1
                    continue

                prev_status = existing.status
                existing.status = item.status
                existing.choice = item.choice
                existing.rejected_json = rejected_json
                existing.reason = item.reason
                existing.scope_json = scope_json
                existing.specs_json = specs_json
                existing.version = item.version
                existing.authors_json = authors_json
                existing.superseded_by = item.superseded_by
                existing.source = item.source
                existing.file_path = item.file_path
                existing.updated_at = now
                session.add(existing)
                updated_count += 1

                if prev_status != item.status:
                    if item.status == "superseded":
                        events_to_emit.append(("decision.superseded", existing, prev_status))
                    elif item.status == "deprecated":
                        events_to_emit.append(("decision.deprecated", existing, prev_status))

        if highest_num is not None:
            counter = session.exec(
                select(SpecCounter).where(
                    SpecCounter.project_id == project.id,
                    SpecCounter.counter_name == "decision",
                )
            ).first()
            desired_next = highest_num + payload.step
            if counter is None:
                session.add(
                    SpecCounter(
                        id=new_id("cnt"),
                        project_id=project.id,
                        counter_name="decision",
                        prefix=payload.prefix,
                        pad=payload.pad,
                        step=payload.step,
                        next_value=desired_next,
                        updated_at=now,
                    )
                )
            elif counter.next_value < desired_next:
                counter.next_value = desired_next
                counter.updated_at = now
                session.add(counter)

        session.commit()

    for event_name, row, ev_prev_status in events_to_emit:
        ev = get_event_bus().publish(
            event=event_name,
            project_slug=project.slug,
            spec_id=row.decision_id,
            actor=principal.username,
            data={
                "title": row.choice,
                "kind": "decision",
                "status": row.status,
                "previous_status": ev_prev_status or "",
                "version": row.version or "",
                "rejected": json.loads(row.rejected_json),
                "reason": row.reason,
                "specs": json.loads(row.specs_json),
                "superseded_by": row.superseded_by,
            },
        )
        schedule_webhook_dispatch(background_tasks, session, project.id, ev)

    return SyncDecisionsResponse(
        project_slug=project.slug,
        created=created_count,
        updated=updated_count,
        unchanged=unchanged_count,
    )


@router.get("/decisions", response_model=list[DecisionLedgerView])
def list_decisions_route(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
    status_filter: str = Query(default="active", alias="status"),
) -> list[DecisionLedgerView]:
    """List synced architectural decisions for a project."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    stmt = select(DecisionLedgerRow).where(DecisionLedgerRow.project_id == project.id)
    cleaned = status_filter.strip().lower()
    if cleaned and cleaned != "all":
        stmt = stmt.where(DecisionLedgerRow.status == cleaned)
    rows = list(session.exec(stmt.order_by(col(DecisionLedgerRow.decision_id))).all())
    return [_to_decision_view(r) for r in rows]


def _to_lesson_view(row: LessonLedgerRow) -> LessonLedgerView:
    return LessonLedgerView(
        lesson_id=row.lesson_id,
        title=row.title,
        status=row.status,
        severity=row.severity,
        source_spec=row.source_spec,
        scope=parse_json_list(row.scope_json),
        tags=parse_json_list(row.tags_json),
        error_signature=row.error_signature,
        promoted_to=row.promoted_to,
        version=row.version,
        authors=parse_json_list(row.authors_json),
        file_path=row.file_path,
        org_wide=bool(row.org_wide),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _upsert_lesson_row(
    session: Session,
    project_id: str,
    item: SyncLessonItem,
    *,
    now: datetime,
) -> tuple[LessonLedgerRow, str]:
    """Upsert a single lesson row with `IntegrityError` retry for multi-DB concurrency."""
    scope_j = json.dumps(item.scope)
    tags_j = json.dumps(item.tags)
    authors_j = json.dumps(item.authors)

    for attempt in range(3):
        existing = session.exec(
            select(LessonLedgerRow).where(
                LessonLedgerRow.project_id == project_id,
                LessonLedgerRow.lesson_id == item.lesson_id,
            )
        ).first()
        if existing is None:
            row = LessonLedgerRow(
                id=new_id("les"),
                project_id=project_id,
                lesson_id=item.lesson_id,
                title=item.title,
                status=item.status,
                severity=item.severity,
                source_spec=item.source_spec,
                scope_json=scope_j,
                tags_json=tags_j,
                error_signature=item.error_signature,
                promoted_to=item.promoted_to,
                version=item.version,
                authors_json=authors_j,
                file_path=item.file_path,
                org_wide=bool(item.org_wide),
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            try:
                session.commit()
                session.refresh(row)
                return row, "created"
            except IntegrityError:
                session.rollback()
                session.expire_all()
                if attempt == 2:
                    raise
                continue

        changed = (
            existing.title != item.title
            or existing.status != item.status
            or existing.severity != item.severity
            or existing.source_spec != item.source_spec
            or existing.scope_json != scope_j
            or existing.tags_json != tags_j
            or existing.error_signature != item.error_signature
            or existing.promoted_to != item.promoted_to
            or existing.version != item.version
            or existing.authors_json != authors_j
            or existing.file_path != item.file_path
            or bool(existing.org_wide) != bool(item.org_wide)
        )
        if not changed:
            return existing, "unchanged"

        existing.title = item.title
        existing.status = item.status
        existing.severity = item.severity
        existing.source_spec = item.source_spec
        existing.scope_json = scope_j
        existing.tags_json = tags_j
        existing.error_signature = item.error_signature
        existing.promoted_to = item.promoted_to
        existing.version = item.version
        existing.authors_json = authors_j
        existing.file_path = item.file_path
        existing.org_wide = bool(item.org_wide)
        existing.updated_at = now
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing, "updated"

    raise RuntimeError("Lesson upsert exhausted retries")


@router.get("/lessons", response_model=list[LessonLedgerView])
def list_lessons_route(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
    status_filter: str = Query(default="active", alias="status"),
    severity: str | None = Query(default=None),
    tag: str | None = Query(default=None),
) -> list[LessonLedgerView]:
    """List synced retrospective lessons learned (LL-*) for a project."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    stmt = select(LessonLedgerRow).where(LessonLedgerRow.project_id == project.id)
    cleaned = status_filter.strip().lower()
    if cleaned and cleaned != "all":
        stmt = stmt.where(LessonLedgerRow.status == cleaned)
    if severity and severity.strip():
        stmt = stmt.where(LessonLedgerRow.severity == severity.strip().lower())
    rows = list(session.exec(stmt.order_by(col(LessonLedgerRow.lesson_id))).all())
    views = [_to_lesson_view(r) for r in rows]
    if tag and tag.strip():
        wanted = tag.strip().lower()
        views = [v for v in views if any(t.lower() == wanted for t in v.tags)]
    return views


@router.put("/lessons/{lesson_id}", response_model=LessonLedgerView)
def upsert_lesson_route(
    slug: str,
    lesson_id: str,
    payload: SyncLessonItem,
    session: SessionDep,
    principal: PrincipalDep,
) -> LessonLedgerView:
    """Create or update a single lesson learned and publish post-commit SSE event."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    now = datetime.now(UTC)
    normalized = payload.model_copy(update={"lesson_id": lesson_id.strip()})
    row, outcome = _upsert_lesson_row(session, project.id, normalized, now=now)
    view = _to_lesson_view(row)
    # Publish strictly AFTER DB commit (HF-0027)
    if outcome in ("created", "updated"):
        get_event_bus().publish(
            event="lesson.updated",
            project_slug=project.slug,
            actor=principal.username,
            spec_id=row.source_spec,
            next_action=f"Review lesson {row.lesson_id}",
            data={
                "lesson_id": row.lesson_id,
                "title": row.title,
                "status": row.status,
                "severity": row.severity,
                "outcome": outcome,
            },
        )
    return view


@router.post("/lessons/sync", response_model=SyncLessonsResponse)
def sync_lessons_route(
    slug: str,
    payload: SyncLessonsRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> SyncLessonsResponse:
    """Bulk-upsert local `LL-*` lessons into Incubator and publish post-commit SSE event."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    now = datetime.now(UTC)
    created_count = 0
    updated_count = 0
    unchanged_count = 0
    pruned_count = 0

    incoming_ids: set[str] = set()
    for item in payload.lessons:
        incoming_ids.add(item.lesson_id)
        _row, outcome = _upsert_lesson_row(session, project.id, item, now=now)
        if outcome == "created":
            created_count += 1
        elif outcome == "updated":
            updated_count += 1
        else:
            unchanged_count += 1

    if payload.prune:
        existing_rows = list(
            session.exec(
                select(LessonLedgerRow).where(LessonLedgerRow.project_id == project.id)
            ).all()
        )
        for row in existing_rows:
            if row.lesson_id not in incoming_ids:
                session.delete(row)
                pruned_count += 1
        if pruned_count > 0:
            session.commit()

    # Publish strictly AFTER all DB commits (HF-0027)
    if created_count or updated_count or pruned_count:
        get_event_bus().publish(
            event="lesson.synced",
            project_slug=project.slug,
            actor=principal.username,
            spec_id=None,
            next_action="Refresh Lessons tab on Spec Board",
            data={
                "created": created_count,
                "updated": updated_count,
                "unchanged": unchanged_count,
                "pruned": pruned_count,
            },
        )

    return SyncLessonsResponse(
        project_slug=project.slug,
        created=created_count,
        updated=updated_count,
        unchanged=unchanged_count,
        pruned=pruned_count,
    )
