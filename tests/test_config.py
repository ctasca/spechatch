from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.config import (
    ConfigError,
    default_project_config,
    load_project_config,
    render_project_config_yaml,
)


def test_default_config_roundtrip(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    assert cfg.project == "demo"
    assert cfg.mode == "strict"
    assert "bugfix" in cfg.paths.kinds
    assert "hotfix" in cfg.paths.kinds
    assert "bugfix" in cfg.tests.required
    assert "hotfix" in cfg.tests.required
    assert cfg.statuses.definitions["done"].category == "complete"
    assert cfg.statuses.definitions["done"].requires_test is True
    assert cfg.statuses.definitions["done"].requires_human_approval is True
    assert cfg.statuses.definitions["clarified"].requires_no_ambiguity is True

    yaml_text = render_project_config_yaml(cfg)
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text(yaml_text, encoding="utf-8")

    loaded = load_project_config(config_file)
    assert loaded == cfg


def test_minimal_yaml_fills_defaults(tmp_path: Path) -> None:
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text("schema_version: 1\nproject: minimal\n", encoding="utf-8")

    loaded = load_project_config(config_file)
    assert loaded.project == "minimal"
    assert loaded.paths.constitution_file == "specs/constitution.md"
    assert loaded.agents.rule_packs == ["spechatch-core"]


def test_missing_config_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_project_config(tmp_path / "missing.yml")


def test_malformed_yaml_raises_config_error(tmp_path: Path) -> None:
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text("project: [unclosed\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="Invalid YAML"):
        load_project_config(config_file)


def test_unknown_counter_reference_raises_config_error(tmp_path: Path) -> None:
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text(
        """
schema_version: 1
project: bad-counters
counters:
  spec:
    counter: nonexistent
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="unknown counter"):
        load_project_config(config_file)


def test_invalid_status_category_raises_config_error(tmp_path: Path) -> None:
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text(
        """
schema_version: 1
project: bad-status
statuses:
  default: draft
  definitions:
    draft:
      category: invalid_category
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="Invalid configuration"):
        load_project_config(config_file)


def test_default_brainstorm_and_nice_to_have_counter_prefixes() -> None:
    cfg = default_project_config("demo")
    assert cfg.counters["brainstorm"].prefix == "BS-"
    assert cfg.counters["brainstorm"].pad == 4
    assert cfg.counters["nice-to-have"].prefix == "NTH-"
    assert cfg.counters["nice-to-have"].pad == 4
