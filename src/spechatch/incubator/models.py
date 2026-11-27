"""SQLModel persistence models and Pydantic API schemas for the spechatch incubator."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, ClassVar, Literal

from pydantic import BaseModel
from pydantic import Field as PydanticField
from sqlalchemy import DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from spechatch.settings import get_settings, prefixed_table_name

ActorType = Literal["human", "agent", "ci"]
GlobalRole = Literal["superuser", "member"]
ProjectRole = Literal["owner", "maintainer", "developer", "viewer"]


# ==============================================================================
# SQLModel Database Tables
# ==============================================================================


class User(SQLModel, table=True):
    """User account record for authentication and authorization."""

    __tablename__: ClassVar[Any] = prefixed_table_name("users")
    __logical_name__: ClassVar[str] = "users"

    id: str = Field(primary_key=True, max_length=64)
    username: str = Field(unique=True, index=True, max_length=128, nullable=False)
    full_name: str = Field(max_length=256, nullable=False)
    role: str = Field(default="member", index=True, max_length=32, nullable=False)
    password_hash: str = Field(max_length=256, nullable=False)
    is_active: bool = Field(default=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
        index=True,
    )


class ApiKey(SQLModel, table=True):
    """Revocable per-developer / per-agent API key (stored as SHA-256 hash only)."""

    __tablename__: ClassVar[Any] = prefixed_table_name("api_keys")
    __logical_name__: ClassVar[str] = "api_keys"

    id: str = Field(primary_key=True, max_length=64)
    user_id: str = Field(index=True, max_length=64, nullable=False)
    name: str = Field(max_length=128, nullable=False)
    key_prefix: str = Field(max_length=32, nullable=False)
    key_hash: str = Field(unique=True, index=True, max_length=64, nullable=False)
    actor_type: str = Field(default="human", max_length=16, nullable=False)
    expires_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
    revoked_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
    last_used_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class Project(SQLModel, table=True):
    """Multi-project tenant record matching `project:` slug in `spechatch.project.yml`."""

    __tablename__: ClassVar[Any] = prefixed_table_name("projects")
    __logical_name__: ClassVar[str] = "projects"

    id: str = Field(primary_key=True, max_length=64)
    slug: str = Field(unique=True, index=True, max_length=128, nullable=False)
    name: str = Field(max_length=256, nullable=False)
    description: str | None = Field(default=None, nullable=True)
    is_active: bool = Field(default=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
        index=True,
    )


class ProjectMembership(SQLModel, table=True):
    """Assigns a user to a project with a project-scoped role."""

    __tablename__: ClassVar[Any] = prefixed_table_name("project_memberships")
    __logical_name__: ClassVar[str] = "project_memberships"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    user_id: str = Field(index=True, max_length=64, nullable=False)
    role: str = Field(default="developer", max_length=32, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class AuthAuditEvent(SQLModel, table=True):
    """Immutable authentication and authorization audit trail."""

    __tablename__: ClassVar[Any] = prefixed_table_name("auth_audit_events")
    __logical_name__: ClassVar[str] = "auth_audit_events"

    id: str = Field(primary_key=True, max_length=64)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    actor_id: str = Field(index=True, max_length=64, nullable=False)
    actor_role: str = Field(max_length=32, nullable=False)
    auth_method: str = Field(max_length=32, nullable=False)
    action: str = Field(index=True, max_length=64, nullable=False)
    resource: str = Field(max_length=128, nullable=False)
    client_ip: str | None = Field(default=None, max_length=45, nullable=True)
    status_code: int = Field(default=200, nullable=False)


_PREFIXED_MODELS: tuple[tuple[type[SQLModel], str], ...] = (
    (User, "users"),
    (ApiKey, "api_keys"),
    (Project, "projects"),
    (ProjectMembership, "project_memberships"),
    (AuthAuditEvent, "auth_audit_events"),
)


def apply_model_table_prefix(prefix: str | None = None) -> str:
    """Dynamically synchronize SQLModel table names with `SPECHATCH_TABLE_PREFIX`."""
    active_prefix = prefix if prefix is not None else get_settings().table_prefix
    for model_cls, logical in _PREFIXED_MODELS:
        new_name = f"{active_prefix}{logical}"
        table = getattr(model_cls, "__table__", None)
        if table is not None and table.name != new_name:
            SQLModel.metadata.remove(table)
            table.name = new_name
            table.fullname = f"{table.schema}.{new_name}" if table.schema else new_name
            SQLModel.metadata._add_table(new_name, table.schema, table)
            model_cls.__tablename__ = new_name
    return active_prefix


# ==============================================================================
# Pydantic HTTP Request / Response Schemas
# ==============================================================================


class HealthResponse(BaseModel):
    status: str = "ok"
    auth_enabled: bool


class MembershipSummary(BaseModel):
    project_slug: str
    role: str


class PrincipalView(BaseModel):
    id: str
    username: str
    full_name: str
    role: str
    actor_type: str
    auth_method: str
    scopes: list[str]
    memberships: list[MembershipSummary] = PydanticField(default_factory=list)


class CreateUserRequest(BaseModel):
    username: str = PydanticField(min_length=1, max_length=128)
    password: str = PydanticField(min_length=8)
    full_name: str = PydanticField(min_length=1, max_length=256)
    role: GlobalRole = "member"


class UserView(BaseModel):
    id: str
    username: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class CreateApiKeyRequest(BaseModel):
    name: str = PydanticField(min_length=1, max_length=128)
    actor_type: ActorType = "human"
    expires_at: datetime | None = None


class ApiKeyView(BaseModel):
    id: str
    user_id: str
    name: str
    key_prefix: str
    actor_type: str
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None
    created_at: datetime


class ApiKeyCreatedResponse(ApiKeyView):
    """Returned ONCE on API key creation; `api_key` is never retrievable again."""

    api_key: str


class CreateProjectRequest(BaseModel):
    slug: str = PydanticField(min_length=1, max_length=128, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = PydanticField(min_length=1, max_length=256)
    description: str | None = None


class ProjectView(BaseModel):
    id: str
    slug: str
    name: str
    description: str | None = None
    is_active: bool
    created_at: datetime


class AssignMemberRequest(BaseModel):
    user_id: str = PydanticField(min_length=1, max_length=64)
    role: ProjectRole = "developer"


class ProjectMemberView(BaseModel):
    id: str
    project_id: str
    user_id: str
    username: str
    full_name: str
    role: str
    created_at: datetime


class AuditEventView(BaseModel):
    id: str
    created_at: datetime
    actor_id: str
    actor_role: str
    auth_method: str
    action: str
    resource: str
    client_ip: str | None = None
    status_code: int
