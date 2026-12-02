"""FastAPI authentication dependencies, Principal resolution, RBAC guards, and bootstrap."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from spechatch.incubator.crypto import hash_password, hash_secret, new_id, secrets_match
from spechatch.incubator.database import get_session
from spechatch.incubator.models import ApiKey, AuthAuditEvent, Project, ProjectMembership, User
from spechatch.incubator.permissions import (
    ANONYMOUS_SCOPES,
    ROLE_SUPERUSER,
    project_role_satisfies,
    scopes_for_global_role,
)
from spechatch.settings import get_settings

SessionDep = Annotated[Session, Depends(get_session)]


@dataclass(frozen=True)
class Principal:
    """Identity and authorization context of the authenticated caller."""

    id: str
    username: str
    full_name: str
    role: str
    actor_type: str
    scopes: frozenset[str]
    auth_method: str = "api_key"
    api_key_id: str | None = None


def anonymous_principal() -> Principal:
    """Caller used when SPECHATCH_AUTH_ENABLED is false (local solo mode)."""
    return Principal(
        id="anonymous",
        username="anonymous",
        full_name="Anonymous Local User",
        role=ROLE_SUPERUSER,
        actor_type="human",
        scopes=ANONYMOUS_SCOPES,
        auth_method="anonymous",
    )


def client_ip(request: Request) -> str:
    """Extract client IP handling standard reverse-proxy headers."""
    for header in ("cf-connecting-ip", "x-real-ip"):
        val = request.headers.get(header)
        if val:
            return val.strip()

    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[0]

    if request.client and request.client.host:
        return request.client.host
    return "127.0.0.1"


def unauthorized(detail: str = "Not authenticated") -> HTTPException:
    """Return HTTP 401 Unauthorized with Bearer challenge."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def resolve_principal_from_api_key(raw_key: str, session: Session) -> Principal:
    """Validate a `shk_*` API key against the database and return its Principal."""
    candidate_hash = hash_secret(raw_key)
    stmt = select(ApiKey).where(ApiKey.key_hash == candidate_hash)
    api_key = session.exec(stmt).first()
    if api_key is None or not secrets_match(api_key.key_hash, candidate_hash):
        raise unauthorized("Invalid API key")

    if api_key.revoked_at is not None:
        raise unauthorized("API key has been revoked")

    now = datetime.now(UTC)
    if api_key.expires_at is not None and _as_utc(api_key.expires_at) <= now:
        raise unauthorized("API key has expired")

    user = session.get(User, api_key.user_id)
    if user is None or not user.is_active:
        raise unauthorized("User inactive or not found")

    api_key.last_used_at = now
    session.add(api_key)
    session.commit()

    return Principal(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        actor_type=api_key.actor_type,
        scopes=scopes_for_global_role(user.role),
        auth_method="api_key",
        api_key_id=api_key.id,
    )


_bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description="Paste your `shk_...` API key.",
)


def get_current_principal(
    request: Request,
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)] = None,
) -> Principal:
    """FastAPI dependency resolving caller principal from Bearer API key or open mode."""
    settings = get_settings()
    if not settings.auth_enabled:
        return anonymous_principal()

    token = ""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        token = credentials.credentials.strip()
    else:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    if not token:
        raise unauthorized()

    return resolve_principal_from_api_key(token, session)


PrincipalDep = Annotated[Principal, Depends(get_current_principal)]


def require_scopes(*scopes: str) -> Callable[..., Principal]:
    """Dependency factory verifying the caller possesses all required global scopes."""

    def dependency(principal: PrincipalDep) -> Principal:
        missing = [s for s in scopes if s not in principal.scopes]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permission: {', '.join(missing)}",
            )
        return principal

    return dependency


def assert_project_access(
    session: Session,
    principal: Principal,
    project_slug: str,
    *,
    min_role: str = "viewer",
    allow_inactive: bool = False,
) -> Project:
    """Resolve a project by slug and enforce project-level membership role."""
    project = session.exec(select(Project).where(Project.slug == project_slug)).first()
    if project is None or (not allow_inactive and not project.is_active):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{project_slug}' not found.",
        )

    if principal.role == ROLE_SUPERUSER:
        return project

    membership = session.exec(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project.id,
            ProjectMembership.user_id == principal.id,
        )
    ).first()

    if membership is None or not project_role_satisfies(membership.role, min_role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires '{min_role}' role on project '{project_slug}'.",
        )
    return project


def record_auth_audit_event(
    session: Session,
    *,
    actor_id: str,
    actor_role: str,
    auth_method: str,
    action: str,
    resource: str,
    ip: str | None = None,
    status_code: int = 200,
) -> None:
    """Persist an immutable entry in `auth_audit_events`."""
    event = AuthAuditEvent(
        id=new_id("evt"),
        created_at=datetime.now(UTC),
        actor_id=actor_id,
        actor_role=actor_role,
        auth_method=auth_method,
        action=action,
        resource=resource,
        client_ip=ip,
        status_code=status_code,
    )
    session.add(event)
    session.commit()


def bootstrap_superuser(
    session: Session,
    *,
    username: str,
    password: str,
    full_name: str = "Administrator",
    bootstrap_api_key: str | None = None,
) -> tuple[User, ApiKey | None]:
    """Idempotently ensure an initial superuser (and optional bootstrap API key) exists."""
    user = session.exec(select(User).where(User.username == username)).first()
    if user is None:
        user = User(
            id=new_id("usr"),
            username=username,
            full_name=full_name,
            role=ROLE_SUPERUSER,
            password_hash=hash_password(password),
            is_active=True,
            created_at=datetime.now(UTC),
        )
        session.add(user)
        session.commit()
        session.refresh(user)

    api_key_obj: ApiKey | None = None
    if bootstrap_api_key:
        key_hash = hash_secret(bootstrap_api_key)
        api_key_obj = session.exec(select(ApiKey).where(ApiKey.key_hash == key_hash)).first()
        if api_key_obj is None:
            api_key_obj = ApiKey(
                id=new_id("key"),
                user_id=user.id,
                name="bootstrap",
                key_prefix=bootstrap_api_key[:12],
                key_hash=key_hash,
                actor_type="human",
                created_at=datetime.now(UTC),
            )
            session.add(api_key_obj)
            session.commit()
            session.refresh(api_key_obj)

    return user, api_key_obj
