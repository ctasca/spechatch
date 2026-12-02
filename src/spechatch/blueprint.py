"""Blueprint Markdown scaffolding with built-in and custom template support."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from spechatch.i18n import DEFAULT_LOCALE, normalize_locale, t
from spechatch.specs import slugify


class BlueprintError(Exception):
    """Raised on invalid blueprint inputs, missing templates, or overwrite conflicts."""


def render_builtin_blueprint(locale: str = DEFAULT_LOCALE) -> str:
    """Return the built-in blueprint template string for `locale` (with `{{tokens}}` intact)."""
    return t("blueprint.body", normalize_locale(locale))


BUILTIN_BLUEPRINT_TEMPLATE = render_builtin_blueprint(DEFAULT_LOCALE)


def _substitute_placeholders(
    template: str,
    *,
    name: str,
    slug: str,
    project: str,
    today_str: str,
) -> str:
    replacements = {
        "{{name}}": name,
        "{{slug}}": slug,
        "{{project}}": project,
        "{{date}}": today_str,
    }
    rendered = template
    for token, value in replacements.items():
        rendered = rendered.replace(token, value)
    return rendered


def create_blueprint(
    cwd: Path,
    *,
    name: str,
    template_path: str | None = None,
    output_path: str | None = None,
    project_name: str | None = None,
    templates_dir: str = ".spechatch/templates",
    force: bool = False,
    today: date | None = None,
    locale: str = DEFAULT_LOCALE,
) -> Path:
    """Render and write a blueprint Markdown document from a custom or built-in template."""
    clean_name = name.strip()
    if not clean_name:
        raise BlueprintError("Blueprint --name must not be empty.")

    active_locale = normalize_locale(locale)
    slug = slugify(clean_name)
    project = (project_name or cwd.resolve().name).strip() or slug
    today_str = (today or date.today()).isoformat()

    # Resolve template: explicit --template > <templates_dir>/blueprint.md > built-in
    if template_path is not None:
        tpl_file = Path(template_path)
        if not tpl_file.is_absolute():
            tpl_file = (cwd / tpl_file).resolve()
        if not tpl_file.is_file():
            raise BlueprintError(f"Blueprint template not found: {tpl_file}")
        raw_template = tpl_file.read_text(encoding="utf-8")
    else:
        local_override = (cwd / templates_dir / "blueprint.md").resolve()
        if local_override.is_file():
            raw_template = local_override.read_text(encoding="utf-8")
        else:
            raw_template = render_builtin_blueprint(active_locale)

    # Resolve target output path
    if output_path is not None:
        target = Path(output_path)
        if not target.is_absolute():
            target = (cwd / target).resolve()
    else:
        target = (cwd / f"{slug}-blueprint.md").resolve()

    if target.exists() and not force:
        raise BlueprintError(f"Blueprint file already exists: {target}. Pass --force to overwrite.")

    rendered = _substitute_placeholders(
        raw_template,
        name=clean_name,
        slug=slug,
        project=project,
        today_str=today_str,
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    return target
