"""Org-level canonical agent pack registry endpoints (E-0003 Phase D / 000063)."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlmodel import col, select

from spechatch.agent_compiler import _scan_text_block
from spechatch.incubator.crypto import new_id
from spechatch.incubator.dependencies import PrincipalDep, SessionDep
from spechatch.incubator.models import (
    OrgAgentPack,
    OrgPackPublishRequest,
    OrgPackSummary,
    OrgPackView,
    ProjectMembership,
)

router = APIRouter(prefix="/api/spechatch/v1/orgs", tags=["orgs"])

_PACK_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def compute_pack_sha256(files: dict[str, str]) -> str:
    """Compute a deterministic SHA-256 hex digest over sorted `(rel_path, content)` pairs."""
    h = hashlib.sha256()
    for rel_path in sorted(files.keys()):
        h.update(rel_path.encode("utf-8"))
        h.update(b"\x00")
        h.update(files[rel_path].replace("\r\n", "\n").encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def _validate_pack_rel_path(rel_path: str) -> str:
    cleaned = rel_path.strip()
    if not cleaned or cleaned.startswith("/") or "\\" in cleaned or ":" in cleaned.split("/", 1)[0]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsafe file path '{rel_path}' in org pack.",
        )
    parts = PurePosixPath(cleaned).parts
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsafe file path '{rel_path}' in org pack.",
        )
    return "/".join(parts)


def _assert_can_publish(session: SessionDep, principal: PrincipalDep) -> None:
    if principal.role == "superuser":
        return
    membership = session.exec(
        select(ProjectMembership).where(
            ProjectMembership.user_id == principal.id,
            col(ProjectMembership.role).in_(("owner", "maintainer")),
        )
    ).first()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Publishing org agent packs requires maintainer, owner, or superuser role.",
        )


def _row_to_files(row: OrgAgentPack) -> dict[str, str]:
    try:
        loaded = json.loads(row.files_json)
        if isinstance(loaded, dict):
            return {str(k): str(v) for k, v in loaded.items()}
    except json.JSONDecodeError:
        pass
    return {}


def _to_summary(row: OrgAgentPack) -> OrgPackSummary:
    files = _row_to_files(row)
    return OrgPackSummary(
        id=row.id,
        name=row.name,
        version=row.version,
        description=row.description,
        file_count=len(files),
        content_sha256=row.content_sha256,
        published_by=row.published_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_view(row: OrgAgentPack) -> OrgPackView:
    files = _row_to_files(row)
    return OrgPackView(
        id=row.id,
        name=row.name,
        version=row.version,
        description=row.description,
        file_count=len(files),
        content_sha256=row.content_sha256,
        published_by=row.published_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        files=files,
    )


@router.post("/packs", response_model=OrgPackView, status_code=status.HTTP_201_CREATED)
def publish_org_pack(
    payload: OrgPackPublishRequest,
    session: SessionDep,
    principal: PrincipalDep,
) -> OrgPackView:
    """Publish or update a versioned org-wide agent pack (maintainer/owner/superuser)."""
    _assert_can_publish(session, principal)

    pack_name = payload.name.strip()
    pack_version = payload.version.strip()
    if not _PACK_NAME_RE.match(pack_name):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid pack name '{pack_name}': must match ^[a-z0-9][a-z0-9_-]*$.",
        )
    if not payload.files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Org pack must include at least one file.",
        )

    normalized_files: dict[str, str] = {}
    for raw_path, content in sorted(payload.files.items()):
        safe_path = _validate_pack_rel_path(raw_path)
        norm_text = content.replace("\r\n", "\n")
        findings = _scan_text_block(f"{pack_name}/{safe_path}", norm_text)
        blocking = [f for f in findings if f.severity in ("critical", "high")]
        if blocking:
            summary = "; ".join(
                f"[{f.severity.upper()}] {f.file}:{f.line} {f.code}" for f in blocking
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Security gate rejected org pack '{pack_name}': {summary}",
            )
        normalized_files[safe_path] = norm_text

    digest = compute_pack_sha256(normalized_files)
    files_json = json.dumps(normalized_files, sort_keys=True)
    now = datetime.now(UTC)

    existing = session.exec(
        select(OrgAgentPack).where(
            OrgAgentPack.name == pack_name,
            OrgAgentPack.version == pack_version,
        )
    ).first()
    if existing is None:
        row = OrgAgentPack(
            id=new_id("opk"),
            name=pack_name,
            version=pack_version,
            description=payload.description.strip(),
            files_json=files_json,
            content_sha256=digest,
            published_by=principal.username,
            created_at=now,
            updated_at=now,
        )
    else:
        row = existing
        row.description = payload.description.strip()
        row.files_json = files_json
        row.content_sha256 = digest
        row.published_by = principal.username
        row.updated_at = now

    session.add(row)
    session.commit()
    session.refresh(row)
    return _to_view(row)


@router.get("/packs", response_model=list[OrgPackSummary])
def list_org_packs(
    session: SessionDep,
    principal: PrincipalDep,
    all_versions: bool = Query(default=False),
) -> list[OrgPackSummary]:
    """List published org agent packs (latest version per pack by default)."""
    _ = principal
    rows = list(
        session.exec(
            select(OrgAgentPack).order_by(
                col(OrgAgentPack.name),
                col(OrgAgentPack.updated_at).desc(),
                col(OrgAgentPack.version).desc(),
            )
        ).all()
    )
    if all_versions:
        return [_to_summary(r) for r in rows]

    latest_by_name: dict[str, OrgAgentPack] = {}
    for row in rows:
        if row.name not in latest_by_name:
            latest_by_name[row.name] = row
    return [_to_summary(r) for r in latest_by_name.values()]


@router.get("/packs/{name}", response_model=OrgPackView)
def get_org_pack(
    name: str,
    session: SessionDep,
    principal: PrincipalDep,
    version: str | None = Query(default=None),
) -> OrgPackView:
    """Fetch a published org agent pack (latest version when `version` is omitted)."""
    _ = principal
    if version:
        row = session.exec(
            select(OrgAgentPack).where(
                OrgAgentPack.name == name,
                OrgAgentPack.version == version,
            )
        ).first()
    else:
        row = session.exec(
            select(OrgAgentPack)
            .where(OrgAgentPack.name == name)
            .order_by(col(OrgAgentPack.updated_at).desc(), col(OrgAgentPack.version).desc())
        ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Org agent pack '{name}'{f'@{version}' if version else ''} not found.",
        )
    return _to_view(row)


@router.delete("/packs/{name}/{version}")
def delete_org_pack(
    name: str,
    version: str,
    session: SessionDep,
    principal: PrincipalDep,
) -> dict[str, Any]:
    """Delete a published org agent pack version (superuser only)."""
    if principal.role != "superuser":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Deleting org agent packs requires superuser role.",
        )
    row = session.exec(
        select(OrgAgentPack).where(
            OrgAgentPack.name == name,
            OrgAgentPack.version == version,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Org agent pack '{name}@{version}' not found.",
        )
    session.delete(row)
    session.commit()
    return {"deleted": True, "name": name, "version": version}
