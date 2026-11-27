"""Multi-project incubator ledger REST routes (atomic IDs, roadmap, tests, abandon, bootstrap)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime

from fastapi import APIRouter, Header, HTTPException, status
from sqlmodel import col, select

from spechatch.incubator.crypto import new_id
from spechatch.incubator.dependencies import (
    PrincipalDep,
    SessionDep,
    assert_project_access,
)
from spechatch.incubator.models import (
    AllocateIdRequest,
    AllocateIdResponse,
    BootstrapRequest,
    BootstrapResponse,
    IdempotencyRecord,
    RecordTestRequest,
    RoadmapRowView,
    SpecCounter,
    SpecLedgerRow,
    SpecTestRun,
    TestRunView,
    UpsertRoadmapRequest,
)

router = APIRouter(prefix="/api/spechatch/v1/projects/{slug}", tags=["ledger"])

# Serializes counter reads/writes inside a process (critical for SQLite concurrency;
# PostgreSQL additionally enforces row-level locking via FOR UPDATE + unique constraints).
_ALLOCATION_LOCK = threading.Lock()


def _to_roadmap_view(row: SpecLedgerRow) -> RoadmapRowView:
    return RoadmapRowView(
        id=row.id,
        spec_id=row.spec_id,
        kind=row.kind,
        title=row.title,
        status=row.status,
        epic_id=row.epic_id,
        version=row.version,
        owner=row.owner,
        content_hash=row.content_hash,
        tasks_done=row.tasks_done,
        tasks_total=row.tasks_total,
        test_status=row.test_status,
        test_content_hash=row.test_content_hash,
        abandoned_at=row.abandoned_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _upsert_roadmap_row(
    session: SessionDep,
    project_id: str,
    payload: UpsertRoadmapRequest,
    default_owner: str,
) -> SpecLedgerRow:
    now = datetime.now(UTC)
    row = session.exec(
        select(SpecLedgerRow).where(
            SpecLedgerRow.project_id == project_id,
            SpecLedgerRow.spec_id == payload.spec_id,
        )
    ).first()

    if row is None:
        row = SpecLedgerRow(
            id=new_id("spc"),
            project_id=project_id,
            spec_id=payload.spec_id,
            kind=payload.kind,
            title=payload.title,
            status=payload.status,
            epic_id=payload.epic_id,
            version=payload.version,
            owner=payload.owner or default_owner,
            content_hash=payload.content_hash,
            tasks_done=payload.tasks_done,
            tasks_total=payload.tasks_total,
            created_at=now,
            updated_at=now,
        )
    else:
        row.kind = payload.kind
        row.title = payload.title
        row.status = payload.status
        row.epic_id = payload.epic_id
        row.version = payload.version
        if payload.owner is not None:
            row.owner = payload.owner
        if payload.content_hash is not None:
            row.content_hash = payload.content_hash
        row.tasks_done = payload.tasks_done
        row.tasks_total = payload.tasks_total
        row.updated_at = now

    session.add(row)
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
        if bind is not None and bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update()

        counter = session.exec(stmt).first()
        now = datetime.now(UTC)

        if counter is None:
            issued_num = payload.start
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
            issued_num = max(counter.next_value, payload.start)
            counter.next_value = issued_num + counter.step
            counter.updated_at = now

        formatted_id = f"{counter.prefix}{issued_num:0{counter.pad}d}"

        idem = IdempotencyRecord(
            id=new_id("idm"),
            project_id=project.id,
            idempotency_key=clean_key,
            counter_name=payload.counter_name,
            allocated_id=formatted_id,
            created_at=now,
        )
        session.add(counter)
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
) -> RoadmapRowView:
    """Create or update a spec row in the project's live roadmap ledger."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    row = _upsert_roadmap_row(session, project.id, payload, default_owner=principal.username)
    session.commit()
    session.refresh(row)
    return _to_roadmap_view(row)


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
    return [_to_roadmap_view(r) for r in rows]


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
    return _to_roadmap_view(row)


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
