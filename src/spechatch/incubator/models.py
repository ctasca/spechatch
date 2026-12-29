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
    current_version: str | None = Field(default=None, max_length=64, nullable=True)
    version_updated_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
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


class SpecCounter(SQLModel, table=True):
    """Per-project atomic counter sequence state."""

    __tablename__: ClassVar[Any] = prefixed_table_name("spec_counters")
    __logical_name__: ClassVar[str] = "spec_counters"
    __table_args__ = (UniqueConstraint("project_id", "counter_name"),)

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    counter_name: str = Field(max_length=64, nullable=False)
    prefix: str = Field(default="", max_length=32, nullable=False)
    next_value: int = Field(default=1, nullable=False)
    pad: int = Field(default=6, nullable=False)
    step: int = Field(default=1, nullable=False)
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class IdempotencyRecord(SQLModel, table=True):
    """Deduplicates retried `POST /ids` allocations per project."""

    __tablename__: ClassVar[Any] = prefixed_table_name("idempotency_records")
    __logical_name__: ClassVar[str] = "idempotency_records"
    __table_args__ = (UniqueConstraint("project_id", "idempotency_key"),)

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    idempotency_key: str = Field(max_length=256, nullable=False)
    counter_name: str = Field(max_length=64, nullable=False)
    allocated_id: str = Field(max_length=64, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class SpecLedgerRow(SQLModel, table=True):
    """Live per-project spec roadmap row stored in the incubator ledger."""

    __tablename__: ClassVar[Any] = prefixed_table_name("spec_ledger")
    __logical_name__: ClassVar[str] = "spec_ledger"
    __table_args__ = (UniqueConstraint("project_id", "spec_id"),)

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    spec_id: str = Field(max_length=64, nullable=False)
    kind: str = Field(index=True, max_length=64, nullable=False)
    title: str = Field(max_length=512, nullable=False)
    status: str = Field(index=True, max_length=64, nullable=False)
    epic_id: str | None = Field(default=None, index=True, max_length=64, nullable=True)
    estimate: int | None = Field(default=None, nullable=True)
    version: str | None = Field(default=None, max_length=64, nullable=True)
    owner: str | None = Field(default=None, max_length=128, nullable=True)
    content_hash: str | None = Field(default=None, max_length=64, nullable=True)
    tasks_done: int = Field(default=0, nullable=False)
    tasks_total: int = Field(default=0, nullable=False)
    test_status: str = Field(default="none", max_length=32, nullable=False)
    test_content_hash: str | None = Field(default=None, max_length=64, nullable=True)
    depends_on_json: str = Field(default="[]", nullable=False)
    rev: int = Field(default=1, nullable=False)
    claimed_by: str | None = Field(default=None, max_length=128, nullable=True)
    lease_expires_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
    constitution_hash: str | None = Field(default=None, max_length=64, nullable=True)
    health: str = Field(default="untested", max_length=32, nullable=False)
    last_regression_commit: str | None = Field(default=None, max_length=64, nullable=True)
    last_regression_branch: str | None = Field(default=None, max_length=128, nullable=True)
    last_regression_test: str | None = Field(default=None, nullable=True)
    closed_reason: str | None = Field(default=None, nullable=True)
    abandoned_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class SpecTestRun(SQLModel, table=True):
    """Recorded spec test execution bound to a content_hash."""

    __tablename__: ClassVar[Any] = prefixed_table_name("spec_test_runs")
    __logical_name__: ClassVar[str] = "spec_test_runs"

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    spec_id: str = Field(index=True, max_length=64, nullable=False)
    result: str = Field(max_length=32, nullable=False)
    content_hash: str | None = Field(default=None, max_length=64, nullable=True)
    commit_sha: str | None = Field(default=None, max_length=64, nullable=True)
    executed_count: int = Field(default=0, nullable=False)
    failed_count: int = Field(default=0, nullable=False)
    actor_id: str = Field(max_length=64, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class SpecApproval(SQLModel, table=True):
    """Immutable human checkpoint sign-off bound to phase, content_hash, and constitution_hash."""

    __tablename__: ClassVar[Any] = prefixed_table_name("spec_approvals")
    __logical_name__: ClassVar[str] = "spec_approvals"

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    spec_id: str = Field(index=True, max_length=64, nullable=False)
    phase: str = Field(max_length=32, nullable=False)
    actor_id: str = Field(max_length=64, nullable=False)
    actor_username: str = Field(max_length=128, nullable=False)
    actor_type: str = Field(max_length=32, nullable=False)
    content_hash: str | None = Field(default=None, max_length=64, nullable=True)
    constitution_hash: str | None = Field(default=None, max_length=64, nullable=True)
    comment: str | None = Field(default=None, nullable=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class SpecRevision(SQLModel, table=True):
    """Living specification revision entry with structured Change Deltas."""

    __tablename__: ClassVar[Any] = prefixed_table_name("spec_revisions")
    __logical_name__: ClassVar[str] = "spec_revisions"

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    spec_id: str = Field(index=True, max_length=64, nullable=False)
    rev: int = Field(nullable=False)
    actor_id: str = Field(max_length=64, nullable=False)
    summary: str = Field(nullable=False)
    delta_added_json: str = Field(default="[]", nullable=False)
    delta_modified_json: str = Field(default="[]", nullable=False)
    delta_removed_json: str = Field(default="[]", nullable=False)
    previous_content_hash: str | None = Field(default=None, max_length=64, nullable=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class ProjectWebhook(SQLModel, table=True):
    """Project-scoped filtered webhook endpoint with optional HMAC-SHA256 signing secret."""

    __tablename__: ClassVar[Any] = prefixed_table_name("project_webhooks")
    __logical_name__: ClassVar[str] = "project_webhooks"

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    url: str = Field(max_length=512, nullable=False)
    events_json: str = Field(default="[]", nullable=False)
    payload_format: str = Field(default="json", max_length=32, nullable=False)
    payload_template: str | None = Field(default=None, nullable=True)
    secret: str | None = Field(default=None, max_length=256, nullable=True)
    is_active: bool = Field(default=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class WebhookDelivery(SQLModel, table=True):
    """Audit record for an outbound webhook delivery attempt."""

    __tablename__: ClassVar[Any] = prefixed_table_name("webhook_deliveries")
    __logical_name__: ClassVar[str] = "webhook_deliveries"

    id: str = Field(primary_key=True, max_length=64)
    webhook_id: str = Field(index=True, max_length=64, nullable=False)
    project_id: str = Field(index=True, max_length=64, nullable=False)
    event: str = Field(max_length=64, nullable=False)
    spec_id: str | None = Field(default=None, max_length=64, nullable=True)
    status_code: int | None = Field(default=None, nullable=True)
    success: bool = Field(default=False, nullable=False)
    latency_ms: float = Field(default=0.0, nullable=False)
    attempts: int = Field(default=1, nullable=False)
    error: str | None = Field(default=None, max_length=512, nullable=True)
    delivered_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class ProjectSettings(SQLModel, table=True):
    """DB-authoritative per-project governance settings (managed by owner / superuser)."""

    __tablename__: ClassVar[Any] = prefixed_table_name("project_settings")
    __logical_name__: ClassVar[str] = "project_settings"

    project_id: str = Field(primary_key=True, max_length=64)
    enforcement_mode: str = Field(default="strict", max_length=32, nullable=False)
    require_human_approval: bool = Field(default=True, nullable=False)
    required_approval_phases_json: str = Field(default='["plan", "implement"]', nullable=False)
    require_tests_for_complete: bool = Field(default=True, nullable=False)
    default_lease_ttl_seconds: int = Field(default=1800, nullable=False)
    max_lease_ttl_seconds: int = Field(default=7200, nullable=False)
    active_constitution_hash: str | None = Field(default=None, max_length=64, nullable=True)
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class OrgAgentPack(SQLModel, table=True):
    """Versioned org-level canonical agent rule/skill pack hosted on the Incubator."""

    __tablename__: ClassVar[Any] = prefixed_table_name("org_agent_packs")
    __logical_name__: ClassVar[str] = "org_agent_packs"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_org_agent_pack_name_version"),)

    id: str = Field(primary_key=True, max_length=64)
    name: str = Field(index=True, max_length=128, nullable=False)
    version: str = Field(max_length=64, nullable=False)
    description: str = Field(default="", max_length=512, nullable=False)
    files_json: str = Field(default="{}", nullable=False)
    content_sha256: str = Field(max_length=64, nullable=False)
    published_by: str = Field(max_length=128, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class DecisionLedgerRow(SQLModel, table=True):
    """Synced architectural decision record stored per project in the Incubator."""

    __tablename__: ClassVar[Any] = prefixed_table_name("decisions")
    __logical_name__: ClassVar[str] = "decisions"
    __table_args__ = (
        UniqueConstraint("project_id", "decision_id", name="uq_decisions_project_decision_id"),
    )

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(
        foreign_key=f"{prefixed_table_name('projects')}.id",
        index=True,
        max_length=64,
        nullable=False,
    )
    decision_id: str = Field(index=True, max_length=64, nullable=False)
    status: str = Field(default="active", index=True, max_length=32, nullable=False)
    choice: str = Field(max_length=1024, nullable=False)
    rejected_json: str = Field(default="[]", nullable=False)
    reason: str = Field(default="", nullable=False)
    scope_json: str = Field(default="[]", nullable=False)
    specs_json: str = Field(default="[]", nullable=False)
    version: str | None = Field(default=None, max_length=64, nullable=True)
    authors_json: str = Field(default="[]", nullable=False)
    superseded_by: str | None = Field(default=None, max_length=64, nullable=True)
    source: str = Field(default="standalone", max_length=32, nullable=False)
    file_path: str | None = Field(default=None, max_length=512, nullable=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class LessonLedgerRow(SQLModel, table=True):
    """Synced retrospective Lesson Learned (LL-*) stored per project in the Incubator."""

    __tablename__: ClassVar[Any] = prefixed_table_name("lessons")
    __logical_name__: ClassVar[str] = "lessons"
    __table_args__ = (
        UniqueConstraint("project_id", "lesson_id", name="uq_lessons_project_lesson_id"),
    )

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(
        foreign_key=f"{prefixed_table_name('projects')}.id",
        index=True,
        max_length=64,
        nullable=False,
    )
    lesson_id: str = Field(index=True, max_length=64, nullable=False)
    title: str = Field(max_length=512, nullable=False)
    status: str = Field(default="active", index=True, max_length=32, nullable=False)
    severity: str = Field(default="medium", index=True, max_length=32, nullable=False)
    source_spec: str | None = Field(default=None, max_length=64, nullable=True)
    scope_json: str = Field(default="[]", nullable=False)
    tags_json: str = Field(default="[]", nullable=False)
    error_signature: str | None = Field(default=None, max_length=512, nullable=True)
    promoted_to: str | None = Field(default=None, max_length=256, nullable=True)
    version: str | None = Field(default=None, max_length=64, nullable=True)
    authors_json: str = Field(default="[]", nullable=False)
    file_path: str | None = Field(default=None, max_length=512, nullable=True)
    org_wide: bool = Field(default=False, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class SpecLink(SQLModel, table=True):
    """Normalized external tracker/PR/doc link attached to a spec in the Incubator."""

    __tablename__: ClassVar[Any] = prefixed_table_name("spec_links")
    __logical_name__: ClassVar[str] = "spec_links"
    __table_args__ = (
        UniqueConstraint("project_id", "spec_id", "url", name="uq_spec_links_project_spec_url"),
    )

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(
        foreign_key=f"{prefixed_table_name('projects')}.id",
        index=True,
        max_length=64,
        nullable=False,
    )
    spec_id: str = Field(index=True, max_length=64, nullable=False)
    provider: str = Field(default="custom", max_length=32, nullable=False)
    kind: str = Field(default="custom", max_length=32, nullable=False)
    ref: str = Field(max_length=128, nullable=False)
    url: str = Field(max_length=512, nullable=False)
    title: str | None = Field(default=None, max_length=512, nullable=True)
    relation: str = Field(default="tracks", max_length=32, nullable=False)
    created_by: str | None = Field(default=None, max_length=128, nullable=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


class BoardSession(SQLModel, table=True):
    """DB-backed single-use launch ticket & project-scoped HttpOnly Spec Board session."""

    __tablename__: ClassVar[Any] = prefixed_table_name("board_sessions")
    __logical_name__: ClassVar[str] = "board_sessions"

    id: str = Field(primary_key=True, max_length=64)
    project_id: str = Field(
        foreign_key=f"{prefixed_table_name('projects')}.id",
        index=True,
        max_length=64,
        nullable=False,
    )
    principal_id: str = Field(max_length=128, nullable=False)
    principal_username: str = Field(max_length=128, nullable=False)
    ticket_hash: str | None = Field(default=None, unique=True, max_length=64, nullable=True)
    ticket_expires_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
    session_hash: str | None = Field(default=None, unique=True, max_length=64, nullable=True)
    session_expires_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
    session_ttl_seconds: int = Field(default=7200, nullable=False)
    revoked_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        nullable=True,
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_type=DateTime(timezone=True),
        nullable=False,
    )


_PREFIXED_MODELS: tuple[tuple[type[SQLModel], str], ...] = (
    (User, "users"),
    (ApiKey, "api_keys"),
    (Project, "projects"),
    (ProjectMembership, "project_memberships"),
    (AuthAuditEvent, "auth_audit_events"),
    (SpecCounter, "spec_counters"),
    (IdempotencyRecord, "idempotency_records"),
    (SpecLedgerRow, "spec_ledger"),
    (SpecTestRun, "spec_test_runs"),
    (SpecApproval, "spec_approvals"),
    (SpecRevision, "spec_revisions"),
    (ProjectWebhook, "project_webhooks"),
    (WebhookDelivery, "webhook_deliveries"),
    (ProjectSettings, "project_settings"),
    (OrgAgentPack, "org_agent_packs"),
    (DecisionLedgerRow, "decisions"),
    (LessonLedgerRow, "lessons"),
    (SpecLink, "spec_links"),
    (BoardSession, "board_sessions"),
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
    status: Literal["ok", "degraded"] = "ok"
    auth_enabled: bool
    version: str = "0.1.0"
    db_status: Literal["ok", "error"] = "ok"
    db_latency_ms: float = 0.0
    db_error: str | None = None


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


TestOutcome = Literal["pass", "fail", "skipped"]


class AllocateIdRequest(BaseModel):
    counter_name: str = PydanticField(default="global", min_length=1, max_length=64)
    prefix: str = PydanticField(default="", max_length=32)
    start: int = PydanticField(default=1, ge=0)
    pad: int = PydanticField(default=6, ge=1, le=16)
    step: int = PydanticField(default=1, ge=1)


class AllocateIdResponse(BaseModel):
    id: str
    counter_name: str
    reused: bool = False


class UpsertRoadmapRequest(BaseModel):
    spec_id: str = PydanticField(min_length=1, max_length=64)
    kind: str = PydanticField(min_length=1, max_length=64)
    title: str = PydanticField(min_length=1, max_length=512)
    status: str = PydanticField(default="draft", min_length=1, max_length=64)
    epic_id: str | None = None
    estimate: int | None = None
    depends_on: list[str] = PydanticField(default_factory=list)
    version: str | None = None
    owner: str | None = None
    content_hash: str | None = None
    constitution_hash: str | None = None
    tasks_done: int = PydanticField(default=0, ge=0)
    tasks_total: int = PydanticField(default=0, ge=0)
    closed_reason: str | None = None
    links: list[dict[str, Any]] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RoadmapRowView(BaseModel):
    id: str
    spec_id: str
    kind: str
    title: str
    status: str
    epic_id: str | None = None
    estimate: int | None = None
    depends_on: list[str] = PydanticField(default_factory=list)
    version: str | None = None
    owner: str | None = None
    content_hash: str | None = None
    constitution_hash: str | None = None
    rev: int = 1
    claimed_by: str | None = None
    lease_expires_at: datetime | None = None
    tasks_done: int
    tasks_total: int
    test_status: str
    test_content_hash: str | None = None
    health: str = "untested"
    last_regression_commit: str | None = None
    last_regression_branch: str | None = None
    last_regression_test: str | None = None
    closed_reason: str | None = None
    abandoned_at: datetime | None = None
    links: list[dict[str, Any]] = PydanticField(default_factory=list)
    created_at: datetime
    updated_at: datetime


class RecordTestRequest(BaseModel):
    result: TestOutcome
    content_hash: str | None = None
    commit_sha: str | None = None
    executed_count: int = PydanticField(default=0, ge=0)
    failed_count: int = PydanticField(default=0, ge=0)


class TestRunView(BaseModel):
    id: str
    spec_id: str
    result: str
    content_hash: str | None = None
    commit_sha: str | None = None
    executed_count: int
    failed_count: int
    actor_id: str
    created_at: datetime


class BootstrapCounterSeed(BaseModel):
    counter_name: str = PydanticField(min_length=1, max_length=64)
    prefix: str = PydanticField(default="", max_length=32)
    next_value: int = PydanticField(ge=1)
    pad: int = PydanticField(default=6, ge=1, le=16)
    step: int = PydanticField(default=1, ge=1)


class BootstrapRequest(BaseModel):
    counters: list[BootstrapCounterSeed] = PydanticField(default_factory=list)
    specs: list[UpsertRoadmapRequest] = PydanticField(default_factory=list)


class BootstrapResponse(BaseModel):
    project_slug: str
    counters_seeded: int
    specs_upserted: int


ApprovalPhase = Literal["specify", "clarify", "plan", "tasks", "implement"]


class ApprovalCreateRequest(BaseModel):
    phase: ApprovalPhase
    content_hash: str | None = None
    constitution_hash: str | None = None
    comment: str | None = None


class ApprovalView(BaseModel):
    id: str
    spec_id: str
    phase: str
    actor_id: str
    actor_username: str
    actor_type: str
    content_hash: str | None = None
    constitution_hash: str | None = None
    comment: str | None = None
    created_at: datetime


class ReviseRequest(BaseModel):
    summary: str = PydanticField(min_length=1)
    added: list[str] = PydanticField(default_factory=list)
    modified: list[str] = PydanticField(default_factory=list)
    removed: list[str] = PydanticField(default_factory=list)


class RevisionView(BaseModel):
    id: str
    spec_id: str
    rev: int
    actor_id: str
    summary: str
    added: list[str] = PydanticField(default_factory=list)
    modified: list[str] = PydanticField(default_factory=list)
    removed: list[str] = PydanticField(default_factory=list)
    previous_content_hash: str | None = None
    created_at: datetime


class ClaimRequest(BaseModel):
    ttl_seconds: int = PydanticField(default=1800, ge=60, le=86400)
    force: bool = False


class ClaimView(BaseModel):
    spec_id: str
    claimed_by: str | None = None
    lease_expires_at: datetime | None = None
    active: bool = False


class EpicProgressView(BaseModel):
    epic_id: str
    title: str
    status: str
    derived_status: str
    total: int
    done: int
    active: int
    open: int
    closed: int
    ready: int
    blocked: int
    children: list[RoadmapRowView] = PydanticField(default_factory=list)


class EpicNextResponse(BaseModel):
    epic_id: str
    ready: list[RoadmapRowView] = PydanticField(default_factory=list)


class DecisionLedgerView(BaseModel):
    decision_id: str
    status: str = "active"
    choice: str
    rejected: list[str] = PydanticField(default_factory=list)
    reason: str = ""
    scope: list[str] = PydanticField(default_factory=list)
    specs: list[str] = PydanticField(default_factory=list)
    version: str | None = None
    authors: list[str] = PydanticField(default_factory=list)
    superseded_by: str | None = None
    source: str = "standalone"
    file_path: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AllocateDecisionRequest(BaseModel):
    prefix: str = PydanticField(default="DEC-", max_length=32)
    start: int = PydanticField(default=1, ge=0)
    pad: int = PydanticField(default=4, ge=1, le=12)
    step: int = PydanticField(default=1, ge=1)
    local_floor: int = PydanticField(default=0, ge=0)


class AllocateDecisionResponse(BaseModel):
    decision_id: str
    counter_value: int
    reused: bool = False


class SyncDecisionItem(BaseModel):
    decision_id: str = PydanticField(min_length=1, max_length=64)
    status: Literal["active", "superseded", "deprecated"] = "active"
    choice: str = PydanticField(min_length=1, max_length=1024)
    rejected: list[str] = PydanticField(default_factory=list)
    reason: str = ""
    scope: list[str] = PydanticField(default_factory=list)
    specs: list[str] = PydanticField(default_factory=list)
    version: str | None = None
    authors: list[str] = PydanticField(default_factory=list)
    superseded_by: str | None = None
    source: Literal["standalone", "inline"] = "standalone"
    file_path: str | None = None


class SyncDecisionsRequest(BaseModel):
    decisions: list[SyncDecisionItem] = PydanticField(default_factory=list)
    prefix: str = PydanticField(default="DEC-", max_length=32)
    pad: int = PydanticField(default=4, ge=1, le=12)
    step: int = PydanticField(default=1, ge=1)


class SyncDecisionsResponse(BaseModel):
    project_slug: str
    created: int = 0
    updated: int = 0
    unchanged: int = 0


class LessonLedgerView(BaseModel):
    lesson_id: str
    title: str
    status: str = "active"
    severity: str = "medium"
    source_spec: str | None = None
    scope: list[str] = PydanticField(default_factory=list)
    tags: list[str] = PydanticField(default_factory=list)
    error_signature: str | None = None
    promoted_to: str | None = None
    version: str | None = None
    authors: list[str] = PydanticField(default_factory=list)
    file_path: str | None = None
    org_wide: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class SyncLessonItem(BaseModel):
    lesson_id: str = PydanticField(min_length=1, max_length=64)
    title: str = PydanticField(min_length=1, max_length=512)
    status: Literal["active", "promoted", "retired"] = "active"
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    source_spec: str | None = None
    scope: list[str] = PydanticField(default_factory=list)
    tags: list[str] = PydanticField(default_factory=list)
    error_signature: str | None = None
    promoted_to: str | None = None
    version: str | None = None
    authors: list[str] = PydanticField(default_factory=list)
    file_path: str | None = None
    org_wide: bool = False


class SyncLessonsRequest(BaseModel):
    lessons: list[SyncLessonItem] = PydanticField(default_factory=list)
    prune: bool = False


class SyncLessonsResponse(BaseModel):
    project_slug: str
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    pruned: int = 0


class ContextResponse(BaseModel):
    project_slug: str
    project_name: str
    active_specs: list[RoadmapRowView] = PydanticField(default_factory=list)
    active_leases: list[ClaimView] = PydanticField(default_factory=list)
    regressed_specs: list[RoadmapRowView] = PydanticField(default_factory=list)
    active_decisions: list[DecisionLedgerView] = PydanticField(default_factory=list)
    active_lessons: list[LessonLedgerView] = PydanticField(default_factory=list)
    focus_spec: RoadmapRowView | None = None
    parent_epic: EpicProgressView | None = None
    upstream_dependencies: list[RoadmapRowView] = PydanticField(default_factory=list)
    active_siblings: list[RoadmapRowView] = PydanticField(default_factory=list)
    constitution_hash: str | None = None


class IncubatorEvent(BaseModel):
    event: str
    project_slug: str
    spec_id: str | None = None
    actor: str
    next_action: str | None = None
    data: dict[str, Any] = PydanticField(default_factory=dict)
    timestamp: datetime


class IngestSpecResult(BaseModel):
    spec_id: str = PydanticField(min_length=1, max_length=64)
    executed_count: int = PydanticField(default=0, ge=0)
    failed_count: int = PydanticField(default=0, ge=0)
    failed_tests: list[str] = PydanticField(default_factory=list)


class IngestTestsRequest(BaseModel):
    commit_sha: str | None = None
    branch: str | None = None
    run_id: str | None = None
    results: list[IngestSpecResult] = PydanticField(default_factory=list)


class StartTestRunRequest(BaseModel):
    run_id: str | None = None
    runner: str | None = None
    branch: str | None = None
    commit_sha: str | None = None
    mode: Literal["auto", "standard", "regression"] = "auto"
    target_spec_ids: list[str] = PydanticField(default_factory=list)
    ttl_seconds: int = PydanticField(default=600, ge=10, le=3600)


class FinishTestRunRequest(BaseModel):
    run_id: str | None = None
    runner: str | None = None
    branch: str | None = None


class ActiveTestRunView(BaseModel):
    run_id: str
    actor: str
    runner: str | None = None
    branch: str | None = None
    commit_sha: str | None = None
    mode: Literal["standard", "regression"] = "standard"
    target_spec_ids: list[str] = PydanticField(default_factory=list)
    started_at: datetime
    expires_at: datetime


class FinishTestRunResponse(BaseModel):
    project_slug: str
    cleared_run_ids: list[str] = PydanticField(default_factory=list)


class IngestTestsResponse(BaseModel):
    project_slug: str
    specs_updated: int
    regressed_spec_ids: list[str] = PydanticField(default_factory=list)
    healthy_spec_ids: list[str] = PydanticField(default_factory=list)


WebhookFormat = Literal["json", "slack", "discord", "teams"]


class WebhookCreateRequest(BaseModel):
    url: str = PydanticField(min_length=1, max_length=512)
    events: list[str] = PydanticField(default_factory=list)
    payload_format: WebhookFormat = "json"
    payload_template: str | None = PydanticField(default=None, max_length=32768)
    secret: str | None = PydanticField(default=None, max_length=256)


class WebhookUpdateRequest(BaseModel):
    events: list[str] | None = None
    payload_format: WebhookFormat | None = None
    payload_template: str | None = PydanticField(default=None, max_length=32768)
    clear_template: bool = False
    is_active: bool | None = None


class WebhookView(BaseModel):
    id: str
    project_id: str
    url: str
    events: list[str] = PydanticField(default_factory=list)
    payload_format: str = "json"
    has_template: bool = False
    has_secret: bool = False
    is_active: bool = True
    created_at: datetime


class WebhookDeliveryView(BaseModel):
    id: str
    webhook_id: str
    project_id: str
    event: str
    spec_id: str | None = None
    status_code: int | None = None
    success: bool = False
    latency_ms: float = 0.0
    attempts: int = 1
    error: str | None = None
    delivered_at: datetime


class ProjectSettingsView(BaseModel):
    project_id: str
    enforcement_mode: Literal["strict", "advisory"] = "strict"
    require_human_approval: bool = True
    required_approval_phases: list[str] = PydanticField(
        default_factory=lambda: ["plan", "implement"]
    )
    require_tests_for_complete: bool = True
    default_lease_ttl_seconds: int = 1800
    max_lease_ttl_seconds: int = 7200
    active_constitution_hash: str | None = None
    updated_at: datetime


class ProjectSettingsUpdateRequest(BaseModel):
    enforcement_mode: Literal["strict", "advisory"] | None = None
    require_human_approval: bool | None = None
    required_approval_phases: list[ApprovalPhase] | None = None
    require_tests_for_complete: bool | None = None
    default_lease_ttl_seconds: int | None = PydanticField(default=None, ge=60, le=86400)
    max_lease_ttl_seconds: int | None = PydanticField(default=None, ge=60, le=86400)
    active_constitution_hash: str | None = None


class ProjectVersionView(BaseModel):
    project_slug: str
    current_version: str | None = None
    updated_at: datetime | None = None


class BumpVersionRequest(BaseModel):
    target: str = "patch"
    scheme: Literal["semver", "calver"] = "semver"
    pre: str | None = None
    local_version: str | None = None


class BumpVersionResponse(BaseModel):
    project_slug: str
    previous: str | None = None
    current: str
    scheme: Literal["semver", "calver"] = "semver"
    reused: bool = False


class UpdateUserRequest(BaseModel):
    full_name: str | None = PydanticField(default=None, max_length=256)
    role: GlobalRole | None = None
    is_active: bool | None = None


class UpdateProjectRequest(BaseModel):
    name: str | None = PydanticField(default=None, min_length=1, max_length=256)
    description: str | None = None
    is_active: bool | None = None


class OrgPackPublishRequest(BaseModel):
    name: str = PydanticField(min_length=1, max_length=128)
    version: str = PydanticField(min_length=1, max_length=64)
    description: str = PydanticField(default="", max_length=512)
    files: dict[str, str] = PydanticField(default_factory=dict)


class OrgPackSummary(BaseModel):
    id: str
    name: str
    version: str
    description: str
    file_count: int
    content_sha256: str
    published_by: str
    created_at: datetime
    updated_at: datetime


class OrgPackView(OrgPackSummary):
    files: dict[str, str] = PydanticField(default_factory=dict)
