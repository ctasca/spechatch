"""Built-in Markdown templates for all spec kinds with optional project overrides."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from spechatch.config import ProjectConfig


@dataclass(frozen=True)
class TemplateContext:
    """Metadata passed to template renderers when scaffolding a new spec."""

    id: str
    kind: str
    title: str
    status: str
    created: str
    updated: str
    epic_id: str | None = None
    depends_on: list[str] = field(default_factory=list)
    version: str | None = None
    authors: list[str] = field(default_factory=list)
    tests_required: bool = False


def render_frontmatter(ctx: TemplateContext) -> str:
    """Serialize normalized YAML frontmatter for a newly created spec."""
    data: dict[str, Any] = {
        "id": ctx.id,
        "kind": ctx.kind,
        "title": ctx.title,
        "status": ctx.status,
    }
    if ctx.epic_id:
        data["epic_id"] = ctx.epic_id
    if ctx.depends_on:
        data["depends_on"] = list(ctx.depends_on)
    if ctx.version:
        data["version"] = ctx.version
    if ctx.authors:
        data["authors"] = list(ctx.authors)
    data["created"] = ctx.created
    data["updated"] = ctx.updated
    data["tests"] = {"required": ctx.tests_required}

    dumped = yaml.safe_dump(data, sort_keys=False, default_flow_style=False).strip()
    return f"---\n{dumped}\n---\n\n"


def _builtin_spec_specification(ctx: TemplateContext) -> str:
    return (
        render_frontmatter(ctx)
        + f"""# {ctx.id} — {ctx.title}

## 1. Intent & Problem

Describe the user need and why this change matters (focus on *what* and *why*, not implementation syntax).

## 2. Scope & Non-Goals

### In Scope
- ...

### Out of Scope
- ...

## 3. Acceptance Criteria (EARS)

- [ ] **AC-1:** WHEN <trigger or condition>, THE SYSTEM SHALL <observable behavior>.

## 4. Edge Cases, Empty States & Error Handling

- Empty / missing input: ...
- Error conditions: ...

## 5. Clarifications / Open Questions

- None yet.
"""
    )


def _builtin_spec_plan(ctx: TemplateContext) -> str:
    return f"""# {ctx.id} — Technical Plan

## 1. Architecture & Modules

Describe impacted modules, interfaces, and data flow.

## 2. Data Contracts & Dependencies

Describe schemas, endpoints, CLI flags, or configuration contracts.

## 3. Test Strategy

List the unit, integration, or end-to-end test files covering the acceptance criteria.
"""


def _builtin_spec_tasks(ctx: TemplateContext) -> str:
    return f"""# {ctx.id} — Atomic Tasks

- [ ] **T1 — First atomic slice:** Scoped for a small, testable PR.
- [ ] **T2 — Tests & verification:** Cover acceptance criteria and verify quality gates.
"""


def _builtin_epic(ctx: TemplateContext) -> str:
    return (
        render_frontmatter(ctx)
        + f"""# {ctx.id} — {ctx.title}

## 1. Goal

High-level objective of this multi-spec initiative.

## 2. Scope & Non-Goals

### In Scope
- ...

### Out of Scope
- ...

## 3. Shared Architecture & Contracts

Shared interfaces, invariants, and boundaries across child specs.

## 4. Integration Acceptance Criteria

- [ ] **IAC-1:** WHEN all child specs are complete, THE SYSTEM SHALL <end-to-end behavior>.
"""
    )


def _builtin_bugfix(ctx: TemplateContext) -> str:
    return (
        render_frontmatter(ctx)
        + f"""# {ctx.id} — {ctx.title}

## 1. Bug Summary & Reproduction Steps

1. ...

## 2. Root Cause

Explain why the defect happens.

## 3. Proposed Fix

Concise description of the minimal fix.

## 4. Regression Test & Acceptance Criteria

- [ ] **AC-1:** WHEN <reproduction scenario>, THE SYSTEM SHALL <expected fixed behavior>.
"""
    )


def _builtin_hotfix(ctx: TemplateContext) -> str:
    return (
        render_frontmatter(ctx)
        + f"""# {ctx.id} — {ctx.title}

## 1. Incident Summary & Impact

Describe the production incident and severity.

## 2. Root Cause & Immediate Fix

Minimal safe fix to restore service.

## 3. Verification & Regression Test

- [ ] **AC-1:** WHEN <incident trigger>, THE SYSTEM SHALL <safe behavior>.
"""
    )


def _builtin_brainstorm(ctx: TemplateContext) -> str:
    return (
        render_frontmatter(ctx)
        + f"""# {ctx.id} — {ctx.title}

## 1. Problem

What problem or opportunity are we exploring?

## 2. Options Considered

1. **Option A:** ...
2. **Option B:** ...

## 3. Recommendation

Which option to pursue and why.

## 4. Open Questions

- ...
"""
    )


def _builtin_nice_to_have(ctx: TemplateContext) -> str:
    return (
        render_frontmatter(ctx)
        + f"""# {ctx.id} — {ctx.title}

## 1. Desire

Describe the nice-to-have capability.

## 2. Why Later

Why this is deferred from the current scope.

## 3. Trigger to Promote

Condition under which this should be promoted to a full spec.
"""
    )


def _builtin_code_review(ctx: TemplateContext) -> str:
    return (
        render_frontmatter(ctx)
        + f"""# {ctx.id} — {ctx.title}

## 1. Spec / Branch Under Review

Reference the target spec ID or PR.

## 2. Findings

- [ ] **Finding 1 (severity):** Description and file reference.

## 3. Verdict

`accept` | `accept-with-follow-ups` | `rework`
"""
    )


def _builtin_generic(ctx: TemplateContext) -> str:
    return (
        render_frontmatter(ctx)
        + f"""# {ctx.id} — {ctx.title}

## 1. Summary

Describe the intent and scope.

## 2. Acceptance Criteria

- [ ] **AC-1:** WHEN <condition>, THE SYSTEM SHALL <behavior>.
"""
    )


def _load_override_template(
    templates_dir: Path,
    kind: str,
    artifact_name: str | None,
    ctx: TemplateContext,
) -> str | None:
    if artifact_name is None:
        candidate = templates_dir / f"{kind}.md"
    else:
        candidate = templates_dir / kind / artifact_name

    if not candidate.is_file():
        return None

    raw = candidate.read_text(encoding="utf-8")
    format_values = {
        "id": ctx.id,
        "kind": ctx.kind,
        "title": ctx.title,
        "status": ctx.status,
        "created": ctx.created,
        "updated": ctx.updated,
        "epic_id": ctx.epic_id or "",
        "version": ctx.version or "",
    }
    rendered = raw
    for key, value in format_values.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", value)
        rendered = rendered.replace(f"{{{key}}}", value)
    return rendered


def render_spec_artifacts(
    config: ProjectConfig,
    cwd: Path,
    ctx: TemplateContext,
) -> dict[str, str]:
    """Render all artifact filenames -> Markdown content for a spec kind.

    For single-file kinds (`artifacts[kind] == ["single"]`), returns `{"" : content}`
    signaling a single `.md` file rather than a multi-file directory.
    """
    templates_dir = Path(config.paths.templates_dir)
    if not templates_dir.is_absolute():
        templates_dir = cwd / templates_dir

    artifact_list = config.artifacts.get(ctx.kind, ["single"])
    if artifact_list == ["single"]:
        override = _load_override_template(templates_dir, ctx.kind, None, ctx)
        if override is not None:
            return {"": override}

        single_renderers = {
            "bugfix": _builtin_bugfix,
            "hotfix": _builtin_hotfix,
            "brainstorm": _builtin_brainstorm,
            "nice-to-have": _builtin_nice_to_have,
            "code-review": _builtin_code_review,
        }
        renderer = single_renderers.get(ctx.kind, _builtin_generic)
        return {"": renderer(ctx)}

    rendered: dict[str, str] = {}
    for artifact in artifact_list:
        override = _load_override_template(templates_dir, ctx.kind, artifact, ctx)
        if override is not None:
            rendered[artifact] = override
            continue

        if artifact == "specification.md":
            rendered[artifact] = _builtin_spec_specification(ctx)
        elif artifact == "plan.md":
            rendered[artifact] = _builtin_spec_plan(ctx)
        elif artifact == "tasks.md":
            rendered[artifact] = _builtin_spec_tasks(ctx)
        elif artifact == "EPIC.md":
            rendered[artifact] = _builtin_epic(ctx)
        else:
            rendered[artifact] = _builtin_generic(ctx)

    return rendered
