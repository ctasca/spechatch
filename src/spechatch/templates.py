"""Built-in Markdown templates for all spec kinds with optional project overrides."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from spechatch.config import ProjectConfig
from spechatch.i18n import DEFAULT_LOCALE, normalize_locale, t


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


def _builtin_spec_specification(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return render_frontmatter(ctx) + t(
        "spec.specification.body", locale, id=ctx.id, title=ctx.title
    )


def _builtin_spec_plan(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return t("spec.plan.body", locale, id=ctx.id)


def _builtin_spec_tasks(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return t("spec.tasks.body", locale, id=ctx.id)


def _builtin_epic(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return render_frontmatter(ctx) + t("epic.body", locale, id=ctx.id, title=ctx.title)


def _builtin_bugfix(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return render_frontmatter(ctx) + t("bugfix.body", locale, id=ctx.id, title=ctx.title)


def _builtin_hotfix(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return render_frontmatter(ctx) + t("hotfix.body", locale, id=ctx.id, title=ctx.title)


def _builtin_brainstorm(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return render_frontmatter(ctx) + t("brainstorm.body", locale, id=ctx.id, title=ctx.title)


def _builtin_nice_to_have(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return render_frontmatter(ctx) + t("nice_to_have.body", locale, id=ctx.id, title=ctx.title)


def _builtin_code_review(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return render_frontmatter(ctx) + t("code_review.body", locale, id=ctx.id, title=ctx.title)


def _builtin_generic(ctx: TemplateContext, locale: str = DEFAULT_LOCALE) -> str:
    return render_frontmatter(ctx) + t("generic.body", locale, id=ctx.id, title=ctx.title)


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
    *,
    locale: str | None = None,
) -> dict[str, str]:
    """Render all artifact filenames -> Markdown content for a spec kind.

    For single-file kinds (`artifacts[kind] == ["single"]`), returns `{"" : content}`
    signaling a single `.md` file rather than a multi-file directory.
    """
    active_locale = normalize_locale(locale if locale is not None else config.locale)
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
        return {"": renderer(ctx, active_locale)}

    rendered: dict[str, str] = {}
    for artifact in artifact_list:
        override = _load_override_template(templates_dir, ctx.kind, artifact, ctx)
        if override is not None:
            rendered[artifact] = override
            continue

        if artifact == "specification.md":
            rendered[artifact] = _builtin_spec_specification(ctx, active_locale)
        elif artifact == "plan.md":
            rendered[artifact] = _builtin_spec_plan(ctx, active_locale)
        elif artifact == "tasks.md":
            rendered[artifact] = _builtin_spec_tasks(ctx, active_locale)
        elif artifact == "EPIC.md":
            rendered[artifact] = _builtin_epic(ctx, active_locale)
        else:
            rendered[artifact] = _builtin_generic(ctx, active_locale)

    return rendered


@dataclass(frozen=True)
class DecisionTemplateContext:
    """Metadata passed to template renderers when creating a standalone decision file."""

    id: str
    status: str
    choice: str
    reason: str
    rejected: list[str] = field(default_factory=list)
    scope: list[str] = field(default_factory=list)
    specs: list[str] = field(default_factory=list)
    version: str | None = None
    created: str = ""
    updated: str = ""
    authors: list[str] = field(default_factory=list)
    superseded_by: str | None = None


def render_decision_frontmatter(ctx: DecisionTemplateContext) -> str:
    """Serialize normalized YAML frontmatter for a standalone decision document."""
    data: dict[str, Any] = {
        "id": ctx.id,
        "status": ctx.status,
        "choice": ctx.choice,
    }
    if ctx.rejected:
        data["rejected"] = list(ctx.rejected)
    data["reason"] = ctx.reason
    if ctx.scope:
        data["scope"] = list(ctx.scope)
    if ctx.specs:
        data["specs"] = list(ctx.specs)
    if ctx.version:
        data["version"] = ctx.version
    if ctx.created:
        data["created"] = ctx.created
    if ctx.updated:
        data["updated"] = ctx.updated
    if ctx.authors:
        data["authors"] = list(ctx.authors)
    if ctx.superseded_by:
        data["superseded_by"] = ctx.superseded_by

    dumped = yaml.safe_dump(
        data, sort_keys=False, default_flow_style=False, allow_unicode=True
    ).strip()
    return f"---\n{dumped}\n---\n\n"


def render_decision_document(
    config: ProjectConfig,
    cwd: Path,
    ctx: DecisionTemplateContext,
    *,
    locale: str | None = None,
) -> str:
    """Render a standalone decision Markdown document using project override or localized default."""
    active_locale = normalize_locale(locale if locale is not None else config.locale)
    templates_dir = Path(config.paths.templates_dir)
    if not templates_dir.is_absolute():
        templates_dir = cwd / templates_dir

    rejected_md = (
        "\n".join(f"- {item}" for item in ctx.rejected)
        if ctx.rejected
        else t("decision.none_bullet", active_locale)
    )
    scope_md = (
        ", ".join(f"`{pat}`" for pat in ctx.scope)
        if ctx.scope
        else t("decision.scope_all", active_locale)
    )
    specs_md = (
        ", ".join(f"`{sid}`" for sid in ctx.specs)
        if ctx.specs
        else t("decision.specs_none", active_locale)
    )
    frontmatter = render_decision_frontmatter(ctx)

    override_path = templates_dir / "decision.md"
    if override_path.is_file():
        raw = override_path.read_text(encoding="utf-8")
        tokens = {
            "id": ctx.id,
            "status": ctx.status,
            "choice": ctx.choice,
            "reason": ctx.reason,
            "rejected_md": rejected_md,
            "scope_md": scope_md,
            "specs_md": specs_md,
            "version": ctx.version or "",
            "created": ctx.created,
            "updated": ctx.updated,
            "authors": ", ".join(ctx.authors),
        }
        rendered = raw
        for key, value in tokens.items():
            rendered = rendered.replace(f"{{{{{key}}}}}", value)
            rendered = rendered.replace(f"{{{key}}}", value)
        if not rendered.lstrip().startswith("---"):
            return frontmatter + rendered.lstrip("\n")
        return rendered

    body = t(
        "decision.body",
        active_locale,
        id=ctx.id,
        choice=ctx.choice,
        reason=ctx.reason,
        rejected_md=rejected_md,
        scope_md=scope_md,
        specs_md=specs_md,
    )
    return frontmatter + body


@dataclass(frozen=True)
class LessonTemplateContext:
    """Metadata passed to template renderers when creating a standalone lesson file."""

    id: str
    title: str
    status: str = "active"
    severity: str = "medium"
    source_spec: str | None = None
    scope: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    error_signature: str | None = None
    promoted_to: str | None = None
    version: str | None = None
    created: str = ""
    updated: str = ""
    authors: list[str] = field(default_factory=list)
    what_happened: str = ""
    root_cause: str = ""
    prevention: str = ""
    verification: str = ""


def render_lesson_frontmatter(ctx: LessonTemplateContext) -> str:
    """Serialize normalized YAML frontmatter for a standalone lesson document."""
    data: dict[str, Any] = {
        "id": ctx.id,
        "title": ctx.title,
        "status": ctx.status,
        "severity": ctx.severity,
    }
    if ctx.source_spec:
        data["source_spec"] = ctx.source_spec
    if ctx.scope:
        data["scope"] = list(ctx.scope)
    if ctx.tags:
        data["tags"] = list(ctx.tags)
    if ctx.error_signature:
        data["error_signature"] = ctx.error_signature
    if ctx.promoted_to:
        data["promoted_to"] = ctx.promoted_to
    if ctx.version:
        data["version"] = ctx.version
    if ctx.created:
        data["created"] = ctx.created
    if ctx.updated:
        data["updated"] = ctx.updated
    if ctx.authors:
        data["authors"] = list(ctx.authors)

    dumped = yaml.safe_dump(
        data, sort_keys=False, default_flow_style=False, allow_unicode=True
    ).strip()
    return f"---\n{dumped}\n---\n\n"


def render_lesson_document(
    config: ProjectConfig,
    cwd: Path,
    ctx: LessonTemplateContext,
    *,
    locale: str | None = None,
) -> str:
    """Render a standalone lesson Markdown document using project override or localized default."""
    active_locale = normalize_locale(locale if locale is not None else config.locale)
    templates_dir = Path(config.paths.templates_dir)
    if not templates_dir.is_absolute():
        templates_dir = cwd / templates_dir

    what_happened = ctx.what_happened.strip() or t("lesson.what_happened_default", active_locale)
    root_cause = ctx.root_cause.strip() or t("lesson.root_cause_default", active_locale)
    prevention = ctx.prevention.strip() or t("lesson.prevention_default", active_locale)
    verification = ctx.verification.strip() or t("lesson.verification_default", active_locale)
    scope_md = (
        ", ".join(f"`{pat}`" for pat in ctx.scope)
        if ctx.scope
        else t("lesson.scope_all", active_locale)
    )
    frontmatter = render_lesson_frontmatter(ctx)

    override_path = templates_dir / "lesson.md"
    if override_path.is_file():
        raw = override_path.read_text(encoding="utf-8")
        tokens = {
            "id": ctx.id,
            "title": ctx.title,
            "status": ctx.status,
            "severity": ctx.severity,
            "source_spec": ctx.source_spec or "",
            "scope_md": scope_md,
            "tags": ", ".join(ctx.tags),
            "error_signature": ctx.error_signature or "",
            "version": ctx.version or "",
            "created": ctx.created,
            "updated": ctx.updated,
            "authors": ", ".join(ctx.authors),
            "what_happened": what_happened,
            "root_cause": root_cause,
            "prevention": prevention,
            "verification": verification,
        }
        rendered = raw
        for key, value in tokens.items():
            rendered = rendered.replace(f"{{{{{key}}}}}", value)
            rendered = rendered.replace(f"{{{key}}}", value)
        if not rendered.lstrip().startswith("---"):
            return frontmatter + rendered.lstrip("\n")
        return rendered

    body = t(
        "lesson.body",
        active_locale,
        id=ctx.id,
        title=ctx.title,
        what_happened=what_happened,
        root_cause=root_cause,
        prevention=prevention,
        verification=verification,
    )
    return frontmatter + body
