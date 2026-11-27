"""Global scopes, project-level RBAC hierarchy, and permission resolution."""

from __future__ import annotations

USERS_MANAGE = "users:manage"
PROJECTS_CREATE = "projects:create"
AUDIT_READ = "audit:read"
API_KEYS_SELF = "api_keys:self"

ALL_GLOBAL_SCOPES: frozenset[str] = frozenset(
    {
        USERS_MANAGE,
        PROJECTS_CREATE,
        AUDIT_READ,
        API_KEYS_SELF,
    }
)

ROLE_SUPERUSER = "superuser"
ROLE_MEMBER = "member"

_GLOBAL_ROLE_SCOPES: dict[str, frozenset[str]] = {
    ROLE_SUPERUSER: ALL_GLOBAL_SCOPES,
    ROLE_MEMBER: frozenset({API_KEYS_SELF}),
}

# Local solo open-mode scopes when SPECHATCH_AUTH_ENABLED is false
ANONYMOUS_SCOPES: frozenset[str] = ALL_GLOBAL_SCOPES

PROJECT_ROLE_RANK: dict[str, int] = {
    "viewer": 1,
    "developer": 2,
    "maintainer": 3,
    "owner": 4,
}


def scopes_for_global_role(role: str) -> frozenset[str]:
    """Return the global permission scopes granted to a global user role."""
    return _GLOBAL_ROLE_SCOPES.get(role, frozenset())


def project_role_satisfies(actual_role: str, required_role: str) -> bool:
    """Return True if `actual_role` meets or exceeds `required_role`."""
    return PROJECT_ROLE_RANK.get(actual_role, 0) >= PROJECT_ROLE_RANK.get(required_role, 999)
