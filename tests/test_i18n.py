"""Tests for BCP 47 multi-lingual support (i18n catalogs, config, templates, roadmap, CLI)."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
import yaml

from spechatch.blueprint import create_blueprint
from spechatch.cli import run_cli
from spechatch.config import ConfigError, ProjectConfig, default_project_config, load_project_config
from spechatch.constitution import render_constitution_markdown
from spechatch.i18n import (
    DEFAULT_LOCALE,
    SUPPORTED_LOCALES,
    LocaleError,
    load_catalog,
    normalize_locale,
    resolve_locale,
    t,
)
from spechatch.roadmap import render_roadmap
from spechatch.specs import SpecRecord
from spechatch.templates import TemplateContext, render_spec_artifacts

_PLACEHOLDER_RE = re.compile(r"\{\{([a-zA-Z0-9_]+)\}\}")


def test_catalog_key_and_placeholder_parity() -> None:
    en_catalog = load_catalog(DEFAULT_LOCALE)
    assert en_catalog, "Default en-US catalog must not be empty"

    for locale in SUPPORTED_LOCALES:
        catalog = load_catalog(locale)
        assert set(catalog.keys()) == set(en_catalog.keys()), (
            f"Locale {locale} keys diverge from {DEFAULT_LOCALE}"
        )
        for key, en_val in en_catalog.items():
            loc_val = catalog[key]
            assert loc_val.strip(), f"Empty translation for {locale}:{key}"
            en_tokens = set(_PLACEHOLDER_RE.findall(en_val))
            loc_tokens = set(_PLACEHOLDER_RE.findall(loc_val))
            assert loc_tokens == en_tokens, (
                f"Placeholder mismatch in {locale}:{key}: {loc_tokens} != {en_tokens}"
            )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("en-US", "en-US"),
        ("en_us", "en-US"),
        ("EN", "en-US"),
        ("es-ES", "es-ES"),
        ("es", "es-ES"),
        ("it-IT", "it-IT"),
        ("it_it", "it-IT"),
        ("IT", "it-IT"),
        ("fr-FR", "fr-FR"),
        ("fr", "fr-FR"),
        ("de-DE", "de-DE"),
        ("de_de", "de-DE"),
        ("de", "de-DE"),
    ],
)
def test_normalize_locale(raw: str, expected: str) -> None:
    assert normalize_locale(raw) == expected


@pytest.mark.parametrize("bad", ["", "   ", "xx-YY", "pt-BR", "ja-JP"])
def test_normalize_locale_rejects_unsupported(bad: str) -> None:
    with pytest.raises(LocaleError, match="Supported locales"):
        normalize_locale(bad)


def test_resolve_locale_precedence() -> None:
    assert resolve_locale() == "en-US"
    assert resolve_locale(project_locale="de") == "de-DE"
    assert resolve_locale(env_locale="fr_fr", project_locale="de-DE") == "fr-FR"
    assert resolve_locale(cli_lang="it-IT", env_locale="fr-FR", project_locale="de-DE") == "it-IT"


def test_t_falls_back_to_en_us_for_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    en_catalog = load_catalog("en-US")
    partial_it = {k: v for k, v in load_catalog("it-IT").items() if k != "constitution.tbd"}

    def _fake_load(locale: str = DEFAULT_LOCALE) -> dict[str, str]:
        return en_catalog if normalize_locale(locale) == "en-US" else partial_it

    monkeypatch.setattr("spechatch.i18n.load_catalog", _fake_load)
    assert t("constitution.tbd", "it-IT") == "TBD"


def test_config_locale_validation_and_default(tmp_path: Path) -> None:
    cfg_default = default_project_config("demo")
    assert cfg_default.locale == "en-US"

    cfg_it = ProjectConfig(project="demo", locale="it_it")
    assert cfg_it.locale == "it-IT"

    bad_file = tmp_path / "spechatch.project.yml"
    bad_file.write_text("schema_version: 1\nproject: demo\nlocale: pt-BR\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="Unsupported locale"):
        load_project_config(bad_file)


@pytest.mark.parametrize(
    ("locale", "expected_spec_heading", "expected_plan_heading", "expected_tasks_heading"),
    [
        ("en-US", "## 1. Intent & Problem", "# 000001 — Technical Plan", "# 000001 — Atomic Tasks"),
        (
            "es-ES",
            "## 1. Propósito y Problema",
            "# 000001 — Plan Técnico",
            "# 000001 — Tareas Atómicas",
        ),
        (
            "it-IT",
            "## 1. Intento e Problema",
            "# 000001 — Piano Tecnico",
            "# 000001 — Attività Atomiche",
        ),
        (
            "fr-FR",
            "## 1. Intention et Problème",
            "# 000001 — Plan Technique",
            "# 000001 — Tâches Atomiques",
        ),
        (
            "de-DE",
            "## 1. Zielsetzung & Problem",
            "# 000001 — Technischer Plan",
            "# 000001 — Atomare Aufgaben",
        ),
    ],
)
def test_render_spec_artifacts_localized_with_canonical_frontmatter(
    tmp_path: Path,
    locale: str,
    expected_spec_heading: str,
    expected_plan_heading: str,
    expected_tasks_heading: str,
) -> None:
    cfg = default_project_config("demo", locale=locale)
    ctx = TemplateContext(
        id="000001",
        kind="spec",
        title="Demo Feature",
        status="draft",
        created="2026-11-29 08:00",
        updated="2026-11-29 08:00",
        tests_required=True,
    )
    rendered = render_spec_artifacts(cfg, tmp_path, ctx)
    spec_md = rendered["specification.md"]
    assert "id: '000001'" in spec_md or "id: 000001" in spec_md
    assert "kind: spec" in spec_md
    assert "status: draft" in spec_md
    assert expected_spec_heading in spec_md
    assert expected_plan_heading in rendered["plan.md"]
    assert expected_tasks_heading in rendered["tasks.md"]


def test_custom_template_override_beats_localized_builtin(tmp_path: Path) -> None:
    cfg = default_project_config("demo", locale="it-IT")
    override_dir = tmp_path / ".spechatch" / "templates" / "spec"
    override_dir.mkdir(parents=True)
    (override_dir / "specification.md").write_text(
        "---\nid: '{{id}}'\nkind: spec\ntitle: {{title}}\nstatus: draft\n---\n\n# Custom Override\n",
        encoding="utf-8",
    )
    ctx = TemplateContext(
        id="000001",
        kind="spec",
        title="Custom",
        status="draft",
        created="2026-11-29 08:00",
        updated="2026-11-29 08:00",
    )
    rendered = render_spec_artifacts(cfg, tmp_path, ctx)
    assert "# Custom Override" in rendered["specification.md"]
    assert "## 1. Intento e Problema" not in rendered["specification.md"]


@pytest.mark.parametrize(
    ("locale", "const_marker", "bp_marker", "roadmap_specs_heading", "roadmap_title_col"),
    [
        ("en-US", "Project Constitution", "Architecture Blueprint", "## Specs", "| ID | Title |"),
        (
            "es-ES",
            "Constitución del Proyecto",
            "Blueprint de Arquitectura",
            "## Especificaciones",
            "| ID | Título |",
        ),
        (
            "it-IT",
            "Costituzione del Progetto",
            "Blueprint di Architettura",
            "## Specifiche",
            "| ID | Titolo |",
        ),
        (
            "fr-FR",
            "Constitution du Projet",
            "Blueprint d'Architecture",
            "## Spécifications",
            "| ID | Titre |",
        ),
        (
            "de-DE",
            "Projektverfassung",
            "Architektur-Blueprint",
            "## Spezifikationen",
            "| ID | Titel |",
        ),
    ],
)
def test_constitution_blueprint_and_roadmap_all_locales(
    tmp_path: Path,
    locale: str,
    const_marker: str,
    bp_marker: str,
    roadmap_specs_heading: str,
    roadmap_title_col: str,
) -> None:
    cfg = default_project_config("demo", locale=locale)

    const_md = render_constitution_markdown(cfg, cwd=tmp_path)
    assert const_marker in const_md

    bp_path = create_blueprint(
        tmp_path,
        name=f"Core {locale}",
        today=date(2026, 11, 29),
        locale=locale,
    )
    assert bp_marker in bp_path.read_text(encoding="utf-8")

    spec_file = tmp_path / "specs" / "000001-demo" / "specification.md"
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    spec_file.write_text("# Demo\n", encoding="utf-8")
    rec = SpecRecord(
        id="000001",
        kind="spec",
        title="Demo",
        status="done",
        path=spec_file.parent,
        primary_file=spec_file,
    )
    rm = render_roadmap(cfg, [rec], tmp_path)
    assert roadmap_specs_heading in rm
    assert roadmap_title_col in rm
    assert "`done`" in rm


def test_cli_init_new_constitute_blueprint_roadmap_and_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. init --lang it-IT writes canonical locale: it-IT
    rc = run_cli(["init", "--lang", "it", "--project", "demo"], cwd=tmp_path)
    assert rc == 0
    raw_cfg = yaml.safe_load((tmp_path / "spechatch.project.yml").read_text(encoding="utf-8"))
    assert raw_cfg["locale"] == "it-IT"

    # 2. constitute uses project locale (it-IT)
    assert run_cli(["constitute"], cwd=tmp_path) == 0
    assert "Costituzione del Progetto" in (tmp_path / "specs" / "constitution.md").read_text(
        encoding="utf-8"
    )

    # 3. SPECHATCH_LOCALE overrides project locale
    monkeypatch.setenv("SPECHATCH_LOCALE", "es-ES")
    assert run_cli(["new", "spec", "Env Override"], cwd=tmp_path) == 0
    spec_md = (tmp_path / "specs" / "000001-env-override" / "specification.md").read_text(
        encoding="utf-8"
    )
    assert "## 1. Propósito y Problema" in spec_md

    # 4. --lang CLI flag overrides SPECHATCH_LOCALE
    assert run_cli(["--lang", "fr-FR", "new", "bugfix", "Cli Override"], cwd=tmp_path) == 0
    bug_md = (tmp_path / "specs" / "bugfixes" / "BUG-0001-cli-override.md").read_text(
        encoding="utf-8"
    )
    assert "## 1. Résumé du Bug et Étapes de Reproduction" in bug_md

    # 5. create blueprint with --lang de-DE
    assert (
        run_cli(["--lang", "de-DE", "create", "blueprint", "--name", "Platform"], cwd=tmp_path) == 0
    )
    assert "Architektur-Blueprint" in (tmp_path / "platform-blueprint.md").read_text(
        encoding="utf-8"
    )

    # 6. roadmap sync & diff with --lang it-IT
    monkeypatch.delenv("SPECHATCH_LOCALE", raising=False)
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    rm_text = (tmp_path / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "## Specifiche" in rm_text
    assert "## Bugfix" in rm_text
    assert run_cli(["roadmap", "diff"], cwd=tmp_path) == 0

    # 7. Invalid --lang fails cleanly
    capsys.readouterr()
    rc_bad = run_cli(["--lang", "pt-BR", "roadmap", "diff"], cwd=tmp_path)
    assert rc_bad == 1
    assert "Unsupported locale" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("locale", "expected_none", "expected_scope"),
    [
        ("en-US", "- None.", "*(repository-wide)*"),
        ("de-DE", "- Keine.", "*(gesamtes Repository)*"),
        ("es-ES", "- Ninguna.", "*(todo el repositorio)*"),
        ("fr-FR", "- Aucune.", "*(ensemble du dépôt)*"),
        ("it-IT", "- Nessuna.", "*(intero repository)*"),
    ],
)
def test_decision_document_localizes_empty_fallbacks_and_modernized_skills(
    locale: str,
    expected_none: str,
    expected_scope: str,
    tmp_path: Path,
) -> None:
    """000129 (AC-1, AC-6, AC-7): Decision fallbacks are localized and broken skill flags are fixed."""
    from spechatch.agents import render_skill
    from spechatch.config import load_project_config
    from spechatch.templates import DecisionTemplateContext, render_decision_document

    assert run_cli(["init", "--project", "locdemo", "--lang", locale], cwd=tmp_path) == 0
    cfg = load_project_config(tmp_path / "spechatch.project.yml")

    dec_md = render_decision_document(
        cfg,
        tmp_path,
        DecisionTemplateContext(
            id="DEC-0001",
            choice="Use SQLite WAL",
            reason="Offline first",
            status="active",
        ),
        locale=locale,
    )
    assert expected_none in dec_md
    assert expected_scope in dec_md

    # Verify AC-1 corrected CLI flags across all 5 locales
    rel_skill = render_skill("spechatch-release", cfg)
    rev_skill = render_skill("spechatch-review", cfg)
    sec_skill = render_skill("spechatch-security", cfg)
    onb_skill = render_skill("spechatch-onboard", cfg)
    assert "--audience release" not in rel_skill
    assert "--audience stakeholders" in rel_skill
    assert "ci summary --diff" not in rev_skill
    assert "ci summary --base" in rev_skill
    assert "spechatch_doctor" in sec_skill
    assert "spechatch board" in onb_skill
    assert "spechatch incubator init" in onb_skill
