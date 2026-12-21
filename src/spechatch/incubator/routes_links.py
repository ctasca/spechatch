"""FastAPI routes for normalized external spec links & JSON-body reverse lookup (E-0008 / 000116)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from pydantic import Field as PydanticField
from sqlmodel import Session, select

from spechatch.incubator.crypto import new_id
from spechatch.incubator.dependencies import PrincipalDep, SessionDep, assert_project_access
from spechatch.incubator.models import SpecLink
from spechatch.links import (
    VALID_LINK_KINDS,
    VALID_LINK_PROVIDERS,
    VALID_LINK_RELATIONS,
    find_unsafe_link_issues,
    normalize_link_url,
)

router = APIRouter(prefix="/api/spechatch/v1/projects/{slug}", tags=["spec-links"])


class SpecLinkUpsertRequest(BaseModel):
    """Request payload for creating or updating a spec's external link."""

    provider: str = PydanticField(default="custom", min_length=1, max_length=32)
    kind: str = PydanticField(default="custom", min_length=1, max_length=32)
    ref: str = PydanticField(min_length=1, max_length=128)
    url: str = PydanticField(min_length=1, max_length=512)
    title: str | None = PydanticField(default=None, max_length=512)
    relation: str = PydanticField(default="tracks", min_length=1, max_length=32)


class SpecLinkQueryRequest(BaseModel):
    """JSON-body reverse-lookup filter for `POST /projects/{slug}/links/query`."""

    ref: str | None = PydanticField(default=None, max_length=128)
    provider: str | None = PydanticField(default=None, max_length=32)
    kind: str | None = PydanticField(default=None, max_length=32)
    spec_id: str | None = PydanticField(default=None, max_length=64)
    url: str | None = PydanticField(default=None, max_length=512)


class SpecLinkView(BaseModel):
    """Serialized external link row returned by the Incubator API."""

    id: str
    project_slug: str
    spec_id: str
    provider: str
    kind: str
    ref: str
    url: str
    title: str | None = None
    relation: str
    created_by: str | None = None
    created_at: datetime


class SpecLinkListResponse(BaseModel):
    """List wrapper returned by spec-links read & reverse-lookup endpoints."""

    project_slug: str
    total: int
    links: list[SpecLinkView] = PydanticField(default_factory=list)


def _validate_link_fields(payload: SpecLinkUpsertRequest) -> str:
    if payload.provider not in VALID_LINK_PROVIDERS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported provider '{payload.provider}'.",
        )
    if payload.kind not in VALID_LINK_KINDS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported kind '{payload.kind}'.",
        )
    if payload.relation not in VALID_LINK_RELATIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported relation '{payload.relation}'.",
        )
    norm_url = normalize_link_url(payload.url)
    issues = find_unsafe_link_issues(norm_url)
    if issues:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=issues[0],
        )
    return norm_url


def to_spec_link_view(row: SpecLink, project_slug: str) -> SpecLinkView:
    return SpecLinkView(
        id=row.id,
        project_slug=project_slug,
        spec_id=row.spec_id,
        provider=row.provider,
        kind=row.kind,
        ref=row.ref,
        url=row.url,
        title=row.title,
        relation=row.relation,
        created_by=row.created_by,
        created_at=row.created_at,
    )


def reconcile_spec_links(
    session: Session,
    project_id: str,
    spec_id: str,
    raw_links: list[dict[str, Any]],
    *,
    actor: str | None,
) -> bool:
    """Atomically reconcile `<table_prefix>spec_links` rows for `(project_id, spec_id)`.

    Returns True if any link row was inserted, updated, or deleted.
    """
    existing = list(
        session.exec(
            select(SpecLink).where(
                SpecLink.project_id == project_id,
                SpecLink.spec_id == spec_id,
            )
        ).all()
    )
    existing_by_url = {normalize_link_url(r.url): r for r in existing}
    desired_by_url: dict[str, SpecLinkUpsertRequest] = {}
    for item in raw_links:
        parsed = SpecLinkUpsertRequest.model_validate(item)
        norm_url = _validate_link_fields(parsed)
        desired_by_url[norm_url] = parsed

    changed = False
    now = datetime.now(UTC)

    for norm_url, req in desired_by_url.items():
        row = existing_by_url.get(norm_url)
        if row is None:
            session.add(
                SpecLink(
                    id=new_id("lnk"),
                    project_id=project_id,
                    spec_id=spec_id,
                    provider=req.provider,
                    kind=req.kind,
                    ref=req.ref.strip(),
                    url=norm_url,
                    title=req.title.strip() if req.title else None,
                    relation=req.relation,
                    created_by=actor,
                    created_at=now,
                )
            )
            changed = True
        else:
            next_title = req.title.strip() if req.title else None
            if (
                row.provider != req.provider
                or row.kind != req.kind
                or row.ref != req.ref.strip()
                or row.title != next_title
                or row.relation != req.relation
            ):
                row.provider = req.provider
                row.kind = req.kind
                row.ref = req.ref.strip()
                row.title = next_title
                row.relation = req.relation
                session.add(row)
                changed = True

    for norm_url, row in existing_by_url.items():
        if norm_url not in desired_by_url:
            session.delete(row)
            changed = True

    return changed


@router.post("/specs/{spec_id}/links", response_model=SpecLinkView)
def upsert_spec_link(
    slug: str,
    spec_id: str,
    payload: SpecLinkUpsertRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> SpecLinkView:
    """Idempotently attach or update an external link on `(project, spec_id)` (`developer+`)."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    norm_url = _validate_link_fields(payload)

    existing = session.exec(
        select(SpecLink).where(
            SpecLink.project_id == project.id,
            SpecLink.spec_id == spec_id,
            SpecLink.url == norm_url,
        )
    ).first()

    if existing is not None:
        existing.provider = payload.provider
        existing.kind = payload.kind
        existing.ref = payload.ref.strip()
        if payload.title is not None:
            existing.title = payload.title.strip() or None
        existing.relation = payload.relation
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return to_spec_link_view(existing, project.slug)

    row = SpecLink(
        id=new_id("lnk"),
        project_id=project.id,
        spec_id=spec_id,
        provider=payload.provider,
        kind=payload.kind,
        ref=payload.ref.strip(),
        url=norm_url,
        title=payload.title.strip() if payload.title else None,
        relation=payload.relation,
        created_by=principal.username,
        created_at=datetime.now(UTC),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return to_spec_link_view(row, project.slug)


@router.get("/specs/{spec_id}/links", response_model=SpecLinkListResponse)
def list_spec_links(
    slug: str,
    spec_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> SpecLinkListResponse:
    """List all external links attached to `spec_id` (`viewer+`)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    rows = list(
        session.exec(
            select(SpecLink)
            .where(SpecLink.project_id == project.id, SpecLink.spec_id == spec_id)
            .order_by(SpecLink.created_at, SpecLink.id)  # type: ignore[arg-type]
        ).all()
    )
    views = [to_spec_link_view(r, project.slug) for r in rows]
    return SpecLinkListResponse(project_slug=project.slug, total=len(views), links=views)


@router.delete("/specs/{spec_id}/links/{link_id}", status_code=status.HTTP_200_OK)
def delete_spec_link(
    slug: str,
    spec_id: str,
    link_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict[str, Any]:
    """Delete a single external link by ID (`developer+`)."""
    project = assert_project_access(session, principal, slug, min_role="developer")
    row = session.exec(
        select(SpecLink).where(
            SpecLink.id == link_id,
            SpecLink.project_id == project.id,
            SpecLink.spec_id == spec_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Link '{link_id}' not found on spec '{spec_id}'.",
        )
    session.delete(row)
    session.commit()
    return {"deleted": True, "id": link_id, "spec_id": spec_id}


@router.get("/links", response_model=SpecLinkListResponse)
def list_project_links(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> SpecLinkListResponse:
    """List all external links across the project with zero query parameters (`viewer+`)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    rows = list(
        session.exec(
            select(SpecLink)
            .where(SpecLink.project_id == project.id)
            .order_by(SpecLink.spec_id, SpecLink.created_at)  # type: ignore[arg-type]
        ).all()
    )
    views = [to_spec_link_view(r, project.slug) for r in rows]
    return SpecLinkListResponse(project_slug=project.slug, total=len(views), links=views)


@router.post("/links/query", response_model=SpecLinkListResponse)
def query_project_links(
    slug: str,
    payload: SpecLinkQueryRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> SpecLinkListResponse:
    """Cross-branch reverse lookup & filtering via JSON body (zero query parameters, `viewer+`)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    stmt = select(SpecLink).where(SpecLink.project_id == project.id)
    if payload.spec_id:
        stmt = stmt.where(SpecLink.spec_id == payload.spec_id.strip())
    if payload.provider:
        stmt = stmt.where(SpecLink.provider == payload.provider.strip())
    if payload.kind:
        stmt = stmt.where(SpecLink.kind == payload.kind.strip())
    if payload.url:
        stmt = stmt.where(SpecLink.url == normalize_link_url(payload.url))

    rows = list(
        session.exec(stmt.order_by(SpecLink.spec_id, SpecLink.created_at)).all()  # type: ignore[arg-type]
    )
    if payload.ref:
        needle = payload.ref.strip().lower()
        rows = [r for r in rows if r.ref.lower() == needle or needle in r.url.lower()]

    views = [to_spec_link_view(r, project.slug) for r in rows]
    return SpecLinkListResponse(project_slug=project.slug, total=len(views), links=views)
