"""Shared Single Source of Truth (SSOT) for SpecHatch setup wizard steps and options (000165).

Both the interactive CLI wizard (`spechatch.wizard`) and the Zero-CLI IDE skill
(`spechatch-setup-wizard` rendered via `spechatch.agents.render_skill`) consume
this module so locales, modes, IDE targets, default skill counts, and optional
skills/rule packs stay permanently synchronized.
"""

from __future__ import annotations

from spechatch.agent_compiler import ADAPTER_REGISTRY
from spechatch.agents import RULE_PACK_CATALOG, SKILL_CATALOG, CatalogEntry
from spechatch.config import default_project_config
from spechatch.i18n import SUPPORTED_LOCALES

WizardOption = tuple[str, str]

WIZARD_LOCALES: tuple[WizardOption, ...] = tuple((loc, loc) for loc in SUPPORTED_LOCALES)

WIZARD_MODES: tuple[WizardOption, ...] = (
    ("strict", "strict (recommended — enforces spec & roadmap gates)"),
    ("advisory", "advisory (non-blocking warnings while adopting SDD)"),
)

WIZARD_IDE_TARGETS: tuple[WizardOption, ...] = tuple(
    (target, target) for target in ADAPTER_REGISTRY
)

_EXCLUDED_PROJECT_OPTIONAL_SKILLS: frozenset[str] = frozenset({"spechatch-setup-wizard"})


def wizard_default_skills() -> tuple[str, ...]:
    """Return the default skills enabled in a newly initialized project config."""
    return tuple(default_project_config(project="project").agents.skills)


def wizard_default_rule_packs() -> tuple[str, ...]:
    """Return the default rule packs enabled in a newly initialized project config."""
    return tuple(default_project_config(project="project").agents.rule_packs)


def wizard_optional_skills() -> tuple[CatalogEntry, ...]:
    """Return catalog skills not enabled by default (excluding global-only setup wizard)."""
    default_skills = set(wizard_default_skills())
    return tuple(
        entry
        for entry in SKILL_CATALOG
        if entry.name not in default_skills and entry.name not in _EXCLUDED_PROJECT_OPTIONAL_SKILLS
    )


def wizard_optional_rule_packs() -> tuple[CatalogEntry, ...]:
    """Return catalog rule packs not enabled by default."""
    default_packs = set(wizard_default_rule_packs())
    return tuple(entry for entry in RULE_PACK_CATALOG if entry.name not in default_packs)


def wizard_optional_skill_names() -> frozenset[str]:
    """Return the set of optional skill names selectable during setup."""
    return frozenset(entry.name for entry in wizard_optional_skills())


def wizard_optional_rule_pack_names() -> frozenset[str]:
    """Return the set of optional rule pack names selectable during setup."""
    return frozenset(entry.name for entry in wizard_optional_rule_packs())


def wizard_optional_pack_options() -> tuple[WizardOption, ...]:
    """Return combined `(name, label)` options for optional rule packs and skills."""
    return tuple(
        (entry.name, f"{entry.name} ({entry.kind}) — {entry.summary}")
        for entry in (*wizard_optional_rule_packs(), *wizard_optional_skills())
    )


def _format_code_list(items: tuple[str, ...]) -> str:
    return ", ".join(f"`{item}`" for item in items)


def wizard_skill_template_vars() -> dict[str, str | int]:
    """Return SSOT template variables injected into `skill.spechatch-setup-wizard.body`."""
    default_skills = wizard_default_skills()
    optional_skills = tuple(entry.name for entry in wizard_optional_skills())
    optional_rule_packs = tuple(entry.name for entry in wizard_optional_rule_packs())
    ide_targets = tuple(key for key, _ in WIZARD_IDE_TARGETS)
    return {
        "wizard_locales": _format_code_list(SUPPORTED_LOCALES),
        "wizard_ide_targets": _format_code_list(ide_targets),
        "wizard_default_skills_count": len(default_skills),
        "wizard_optional_skills": _format_code_list(optional_skills),
        "wizard_optional_rule_packs": _format_code_list(optional_rule_packs),
    }
