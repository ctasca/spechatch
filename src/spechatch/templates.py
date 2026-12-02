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
