"""FastAPI routes for health, users, API keys, projects, memberships, and audit logs."""

from __future__ import annotations

from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlmodel import col, select

from spechatch.incubator.crypto import generate_api_key, hash_password, new_id
from spechatch.incubator.database import ping_database
from spechatch.incubator.dependencies import (
    Principal,
    PrincipalDep,
    SessionDep,
    assert_project_access,
    client_ip,
    record_auth_audit_event,
    require_scopes,
)
from spechatch.incubator.models import (
    ApiKey,
    ApiKeyCreatedResponse,
    ApiKeyView,
    AssignMemberRequest,
    AuditEventView,
    AuthAuditEvent,
    CreateApiKeyRequest,
    CreateProjectRequest,
    CreateUserRequest,
    HealthResponse,
    MembershipSummary,
    PrincipalView,
    Project,
    ProjectMembership,
    ProjectMemberView,
    ProjectSettings,
    ProjectView,
    UpdateProjectRequest,
    UpdateUserRequest,
    User,
    UserView,
)
from spechatch.incubator.permissions import (
    AUDIT_READ,
    PROJECTS_CREATE,
    ROLE_SUPERUSER,
    USERS_MANAGE,
)
from spechatch.settings import get_settings

router = APIRouter(prefix="/api/spechatch/v1", tags=["auth-and-projects"])


def _to_user_view(user: User) -> UserView:
    return UserView(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _to_api_key_view(key: ApiKey) -> ApiKeyView:
    return ApiKeyView(
        id=key.id,
        user_id=key.user_id,
        name=key.name,
        key_prefix=key.key_prefix,
        actor_type=key.actor_type,
        expires_at=key.expires_at,
        revoked_at=key.revoked_at,
        last_used_at=key.last_used_at,
        created_at=key.created_at,
    )


def _to_project_view(project: Project) -> ProjectView:
    return ProjectView(
        id=project.id,
        slug=project.slug,
        name=project.name,
        description=project.description,
        is_active=project.is_active,
        created_at=project.created_at,
    )


def _app_version() -> str:
    try:
        return pkg_version("spechatch")
    except PackageNotFoundError:
        return "0.1.0"


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse | Response:
    """Unauthenticated liveness/readiness endpoint with live database ping (`SELECT 1`)."""
    settings = get_settings()
    ok, db_latency_ms, db_error = ping_database(settings.effective_database_url)
    payload = HealthResponse(
        status="ok" if ok else "degraded",
        auth_enabled=settings.auth_enabled,
        version=_app_version(),
        db_status="ok" if ok else "error",
        db_latency_ms=db_latency_ms,
        db_error=db_error,
    )
    if not ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )
    return payload


@router.get("/auth/me", response_model=PrincipalView)
def auth_me(principal: PrincipalDep, session: SessionDep) -> PrincipalView:
    """Return the authenticated caller's identity, actor_type, scopes, and project memberships."""
    memberships: list[MembershipSummary] = []
    if principal.id != "anonymous":
        rows = session.exec(
            select(ProjectMembership, Project)
            .where(ProjectMembership.user_id == principal.id)
            .where(ProjectMembership.project_id == Project.id)
        ).all()
        memberships = [
            MembershipSummary(project_slug=proj.slug, role=mem.role) for mem, proj in rows
        ]

    return PrincipalView(
        id=principal.id,
        username=principal.username,
        full_name=principal.full_name,
        role=principal.role,
        actor_type=principal.actor_type,
        auth_method=principal.auth_method,
        scopes=sorted(principal.scopes),
        memberships=memberships,
    )


@router.post("/users", response_model=UserView, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    request: Request,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_scopes(USERS_MANAGE))],
) -> UserView:
    """Create a new developer or superuser account."""
    existing = session.exec(select(User).where(User.username == payload.username)).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' already exists.",
        )

    user = User(
        id=new_id("usr"),
        username=payload.username,
        full_name=payload.full_name,
        role=payload.role,
        password_hash=hash_password(payload.password),
        is_active=True,
        created_at=datetime.now(UTC),
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    record_auth_audit_event(
        session,
        actor_id=principal.id,
        actor_role=principal.role,
        auth_method=principal.auth_method,
        action="user.create",
        resource=f"user:{user.id}",
        ip=client_ip(request),
        status_code=status.HTTP_201_CREATED,
    )
    return _to_user_view(user)


@router.get("/users", response_model=list[UserView])
def list_users(
    session: SessionDep,
    _principal: Annotated[Principal, Depends(require_scopes(USERS_MANAGE))],
) -> list[UserView]:
    """List all user accounts (superuser only)."""
    users = session.exec(select(User).order_by(col(User.created_at))).all()
    return [_to_user_view(u) for u in users]


@router.patch("/users/{user_id}", response_model=UserView)
def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    request: Request,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_scopes(USERS_MANAGE))],
) -> UserView:
    """Update a user's full_name, role, or active status (superuser only)."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found.",
        )

    removing_superuser = (
        user.role == ROLE_SUPERUSER
        and user.is_active
        and (
            (payload.is_active is False)
            or (payload.role is not None and payload.role != ROLE_SUPERUSER)
        )
    )
    if removing_superuser:
        active_superusers = session.exec(
            select(User).where(User.role == ROLE_SUPERUSER, User.is_active == True)  # noqa: E712
        ).all()
        if len(active_superusers) <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot demote or deactivate the last remaining active superuser.",
            )

    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active

    session.add(user)
    session.commit()
    session.refresh(user)

    record_auth_audit_event(
        session,
        actor_id=principal.id,
        actor_role=principal.role,
        auth_method=principal.auth_method,
        action="user.update",
        resource=f"user:{user.id}",
        ip=client_ip(request),
        status_code=status.HTTP_200_OK,
    )
    return _to_user_view(user)


@router.post(
    "/users/{user_id}/api-keys",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_api_key(
    user_id: str,
    payload: CreateApiKeyRequest,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
) -> ApiKeyCreatedResponse:
    """Issue a new revocable `shk_*` API key for `user_id` (self or superuser)."""
    if principal.id != user_id and USERS_MANAGE not in principal.scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot create API keys for another user.",
        )

    target_user = session.get(User, user_id)
    if target_user is None or not target_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found.",
        )

    plaintext, prefix, key_hash = generate_api_key()
    key_row = ApiKey(
        id=new_id("key"),
        user_id=user_id,
        name=payload.name,
        key_prefix=prefix,
        key_hash=key_hash,
        actor_type=payload.actor_type,
        expires_at=payload.expires_at,
        created_at=datetime.now(UTC),
    )
    session.add(key_row)
    session.commit()
    session.refresh(key_row)

    record_auth_audit_event(
        session,
        actor_id=principal.id,
        actor_role=principal.role,
        auth_method=principal.auth_method,
        action="api_key.create",
        resource=f"api_key:{key_row.id}",
        ip=client_ip(request),
        status_code=status.HTTP_201_CREATED,
    )
    return ApiKeyCreatedResponse(
        **_to_api_key_view(key_row).model_dump(),
        api_key=plaintext,
    )


@router.get("/users/{user_id}/api-keys", response_model=list[ApiKeyView])
def list_api_keys(
    user_id: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[ApiKeyView]:
    """List masked API keys for `user_id` (self or superuser)."""
    if principal.id != user_id and USERS_MANAGE not in principal.scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot view API keys for another user.",
        )
    keys = session.exec(
        select(ApiKey).where(ApiKey.user_id == user_id).order_by(col(ApiKey.created_at))
    ).all()
    return [_to_api_key_view(k) for k in keys]


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: str,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
) -> None:
    """Revoke an active API key (owner or superuser)."""
    key_row = session.get(ApiKey, key_id)
    if key_row is None or key_row.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Active API key '{key_id}' not found.",
        )

    if principal.id != key_row.user_id and USERS_MANAGE not in principal.scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot revoke another user's API key.",
        )

    key_row.revoked_at = datetime.now(UTC)
    session.add(key_row)
    session.commit()

    record_auth_audit_event(
        session,
        actor_id=principal.id,
        actor_role=principal.role,
        auth_method=principal.auth_method,
        action="api_key.revoke",
        resource=f"api_key:{key_row.id}",
        ip=client_ip(request),
        status_code=status.HTTP_204_NO_CONTENT,
    )


@router.post("/projects", response_model=ProjectView, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: CreateProjectRequest,
    request: Request,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require_scopes(PROJECTS_CREATE))],
) -> ProjectView:
    """Create a new project in the incubator."""
    existing = session.exec(select(Project).where(Project.slug == payload.slug)).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Project '{payload.slug}' already exists.",
        )

    now = datetime.now(UTC)
    project = Project(
        id=new_id("prj"),
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        is_active=True,
        created_at=now,
    )
    session.add(project)
    session.add(ProjectSettings(project_id=project.id, updated_at=now))
    session.commit()
    session.refresh(project)

    record_auth_audit_event(
        session,
        actor_id=principal.id,
        actor_role=principal.role,
        auth_method=principal.auth_method,
        action="project.create",
        resource=f"project:{project.slug}",
        ip=client_ip(request),
        status_code=status.HTTP_201_CREATED,
    )
    return _to_project_view(project)


@router.get("/projects", response_model=list[ProjectView])
def list_projects(
    session: SessionDep,
    principal: PrincipalDep,
) -> list[ProjectView]:
    """List all active projects (superuser) or only projects assigned to the caller."""
    if principal.role == ROLE_SUPERUSER:
        projects = session.exec(
            select(Project).where(Project.is_active).order_by(col(Project.slug))
        ).all()
        return [_to_project_view(p) for p in projects]

    rows = session.exec(
        select(Project)
        .join(ProjectMembership, col(ProjectMembership.project_id) == col(Project.id))
        .where(ProjectMembership.user_id == principal.id)
        .where(Project.is_active)
        .order_by(col(Project.slug))
    ).all()
    return [_to_project_view(p) for p in rows]


@router.get("/projects/{slug}", response_model=ProjectView)
def get_project(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> ProjectView:
    """Get a single project (requires at least `viewer` role or superuser)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    return _to_project_view(project)


@router.patch("/projects/{slug}", response_model=ProjectView)
def update_project(
    slug: str,
    payload: UpdateProjectRequest,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
) -> ProjectView:
    """Update a project's name, description, or active status (project owner or superuser)."""
    project = assert_project_access(
        session, principal, slug, min_role="owner", allow_inactive=True
    )
    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description
    if payload.is_active is not None:
        project.is_active = payload.is_active

    session.add(project)
    session.commit()
    session.refresh(project)

    record_auth_audit_event(
        session,
        actor_id=principal.id,
        actor_role=principal.role,
        auth_method=principal.auth_method,
        action="project.update",
        resource=f"project:{project.slug}",
        ip=client_ip(request),
        status_code=status.HTTP_200_OK,
    )
    return _to_project_view(project)


@router.post(
    "/projects/{slug}/members",
    response_model=ProjectMemberView,
    status_code=status.HTTP_201_CREATED,
)
def assign_project_member(
    slug: str,
    payload: AssignMemberRequest,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
) -> ProjectMemberView:
    """Assign or update a user's role on a project (superuser or project maintainer/owner)."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")

    user = session.get(User, payload.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{payload.user_id}' not found.",
        )

    existing = session.exec(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project.id,
            ProjectMembership.user_id == user.id,
        )
    ).first()
    if existing is not None:
        existing.role = payload.role
        session.add(existing)
        session.commit()
        session.refresh(existing)
        membership = existing
    else:
        membership = ProjectMembership(
            id=new_id("mem"),
            project_id=project.id,
            user_id=user.id,
            role=payload.role,
            created_at=datetime.now(UTC),
        )
        session.add(membership)
        session.commit()
        session.refresh(membership)

    record_auth_audit_event(
        session,
        actor_id=principal.id,
        actor_role=principal.role,
        auth_method=principal.auth_method,
        action="project.member.assign",
        resource=f"project:{project.slug}/user:{user.id}",
        ip=client_ip(request),
        status_code=status.HTTP_201_CREATED,
    )
    return ProjectMemberView(
        id=membership.id,
        project_id=project.id,
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=membership.role,
        created_at=membership.created_at,
    )


@router.get("/projects/{slug}/members", response_model=list[ProjectMemberView])
def list_project_members(
    slug: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> list[ProjectMemberView]:
    """List members assigned to a project (requires at least `viewer` role)."""
    project = assert_project_access(session, principal, slug, min_role="viewer")
    rows = session.exec(
        select(ProjectMembership, User)
        .where(ProjectMembership.project_id == project.id)
        .where(ProjectMembership.user_id == User.id)
        .order_by(col(User.username))
    ).all()
    return [
        ProjectMemberView(
            id=mem.id,
            project_id=project.id,
            user_id=user.id,
            username=user.username,
            full_name=user.full_name,
            role=mem.role,
            created_at=mem.created_at,
        )
        for mem, user in rows
    ]


@router.delete("/projects/{slug}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_project_member(
    slug: str,
    user_id: str,
    request: Request,
    session: SessionDep,
    principal: PrincipalDep,
) -> None:
    """Remove a user's membership from a project (superuser or project maintainer/owner)."""
    project = assert_project_access(session, principal, slug, min_role="maintainer")
    membership = session.exec(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project.id,
            ProjectMembership.user_id == user_id,
        )
    ).first()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' is not a member of project '{slug}'.",
        )

    session.delete(membership)
    session.commit()

    record_auth_audit_event(
        session,
        actor_id=principal.id,
        actor_role=principal.role,
        auth_method=principal.auth_method,
        action="project.member.remove",
        resource=f"project:{project.slug}/user:{user_id}",
        ip=client_ip(request),
        status_code=status.HTTP_204_NO_CONTENT,
    )


@router.get("/audit", response_model=list[AuditEventView])
def list_audit_events(
    session: SessionDep,
    _principal: Annotated[Principal, Depends(require_scopes(AUDIT_READ))],
    limit: int = 100,
) -> list[AuditEventView]:
    """Return recent security audit events (superuser only)."""
    clamped = max(1, min(limit, 500))
    events = session.exec(
        select(AuthAuditEvent).order_by(col(AuthAuditEvent.created_at).desc()).limit(clamped)
    ).all()
    return [
        AuditEventView(
            id=ev.id,
            created_at=ev.created_at,
            actor_id=ev.actor_id,
            actor_role=ev.actor_role,
            auth_method=ev.auth_method,
            action=ev.action,
            resource=ev.resource,
            client_ip=ev.client_ip,
            status_code=ev.status_code,
        )
        for ev in events
    ]
