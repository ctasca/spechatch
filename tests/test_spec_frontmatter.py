"""Tests for strict Pydantic SpecFrontmatter validation (HF-0012)."""

from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.config import ProjectConfig, load_project_config
from spechatch.specs import _parse_spec_file, discover_specs, validate_spec_frontmatter
from spechatch.verify import verify_repository

REPO_ROOT = Path(__file__).resolve().parent.parent


def _base_frontmatter(**overrides: object) -> dict[str, object]:
    fm: dict[str, object] = {
        "id": "000099",
        "kind": "spec",
        "title": "Sample Spec",
        "status": "draft",
    }
    fm.update(overrides)
    return fm


def test_epic_typo_fails_with_did_you_mean_epic_id(tmp_path: Path) -> None:
    """AC-1: Misspelled `epic:` fails parsing and `spechatch verify` with `epic_id` hint."""
    spec_dir = tmp_path / "specs" / "000001-demo"
    spec_dir.mkdir(parents=True)
    spec_file = spec_dir / "specification.md"
    spec_file.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Demo Spec\n"
        "status: draft\n"
        "epic: E-0006\n"
        "---\n\n"
        "# Demo\n",
        encoding="utf-8",
    )

    record, error = _parse_spec_file(spec_file, spec_dir)
    assert record is None
    assert error is not None
    assert "Unknown frontmatter key 'epic'" in error
    assert "did you mean 'epic_id'?" in error

    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    report = verify_repository(ProjectConfig(project="demo"), tmp_path, check_roadmap=False)
    assert not report.passed
    assert any(
        "Unknown frontmatter key 'epic'" in f.message and "epic_id" in f.message
        for f in report.findings
    )


@pytest.mark.parametrize(
    ("typo_key", "expected_suggestion"),
    [
        ("epic", "epic_id"),
        ("author", "authors"),
        ("depends", "depends_on"),
        ("dep", "depends_on"),
        ("test", "tests"),
        ("file", "files"),
        ("contract", "contracts"),
        ("decision", "decisions"),
        ("statu", "status"),
        ("versoin", "version"),
    ],
)
def test_common_typos_produce_close_match_suggestions(
    typo_key: str,
    expected_suggestion: str,
) -> None:
    """AC-2: Singular, short, and fuzzy typos suggest the canonical frontmatter key."""
    validated, errors = validate_spec_frontmatter(_base_frontmatter(**{typo_key: "placeholder"}))
    assert validated is None
    assert len(errors) == 1
    assert f"Unknown frontmatter key '{typo_key}'" in errors[0]
    assert f"did you mean '{expected_suggestion}'?" in errors[0]


def test_unrelated_unknown_key_suggests_metadata_namespace() -> None:
    """Unknown custom keys without a close match guide users to `metadata:`."""
    validated, errors = validate_spec_frontmatter(_base_frontmatter(jira_ticket="PROJ-42"))
    assert validated is None
    assert len(errors) == 1
    assert "Unknown frontmatter key 'jira_ticket'" in errors[0]
    assert "metadata:" in errors[0]


@pytest.mark.parametrize(
    ("overrides", "expected_field"),
    [
        ({"depends_on": "000001"}, "depends_on"),
        ({"authors": "alice"}, "authors"),
        ({"files": "src/app.py"}, "files"),
        ({"tests": "pytest"}, "tests"),
        ({"decisions": "DEC-001"}, "decisions"),
        ({"epic_id": ["E-0001"]}, "epic_id"),
        ({"metadata": "not-a-dict"}, "metadata"),
        ({"status": ""}, "status"),
    ],
)
def test_invalid_field_types_are_rejected(
    overrides: dict[str, object],
    expected_field: str,
) -> None:
    """AC-3: Wrong YAML types for canonical fields fail validation cleanly."""
    validated, errors = validate_spec_frontmatter(_base_frontmatter(**overrides))
    assert validated is None
    assert errors
    assert any(expected_field in err for err in errors)


def test_all_canonical_keys_and_metadata_escape_hatch_pass() -> None:
    """AC-4: All canonical frontmatter fields and custom `metadata:` keys validate cleanly."""
    fm = _base_frontmatter(
        epic_id="E-0006",
        depends_on=["000089"],
        version="0.83.2",
        authors=["@ctasca"],
        created="2026-12-15 09:53",
        updated="2026-12-15 09:55",
        completed="2026-12-15",
        tests={"required": True, "paths": ["tests/test_spec_frontmatter.py"]},
        files=["src/spechatch/specs.py"],
        contracts=["SpecFrontmatter"],
        decisions=[],
        promoted_from="NTH-0001",
        promoted_to="000100",
        hatched_from=["src/spechatch/specs.py"],
        metadata={"jira": "PROJ-123", "priority": "P1"},
    )
    validated, errors = validate_spec_frontmatter(fm)
    assert errors == []
    assert validated is not None
    assert validated.epic_id == "E-0006"
    assert validated.depends_on == ["000089"]
    assert validated.hatched_from == ["src/spechatch/specs.py"]
    assert validated.metadata == {"jira": "PROJ-123", "priority": "P1"}


def test_dogfood_all_repo_specs_pass_strict_frontmatter_validation() -> None:
    """AC-5: Every existing spec in the spechatch repository passes strict validation."""
    config = load_project_config(REPO_ROOT / "spechatch.project.yml")
    records, errors = discover_specs(config, REPO_ROOT)
    assert errors == []
    assert len(records) >= 130


def test_frontmatter_accepts_optional_scope_globs() -> None:
    """000113: SpecFrontmatter accepts optional `scope:` list of path globs."""
    model, errors = validate_spec_frontmatter(
        {
            "id": "000113",
            "kind": "spec",
            "title": "Scope Guard",
            "status": "in_progress",
            "scope": ["src/payments/**", "src/billing/core.py"],
        }
    )
    assert errors == []
    assert model is not None
    assert model.scope == ["src/payments/**", "src/billing/core.py"]

    # Non-list scope fails cleanly
    bad_model, bad_errors = validate_spec_frontmatter(
        {
            "id": "000113",
            "kind": "spec",
            "title": "Scope Guard",
            "status": "in_progress",
            "scope": "src/payments/**",
        }
    )
    assert bad_model is None
    assert bad_errors
