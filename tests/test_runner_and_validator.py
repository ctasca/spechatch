from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.config import default_project_config
from spechatch.runner import CLARIFY_MARKER, validate_specs
from spechatch.specs import SpecError, create_spec


def test_valid_draft_spec_passes(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    spec = create_spec(cfg, tmp_path, kind="spec", title="Clean Spec")

    # Even with [NEEDS CLARIFICATION], draft status is allowed
    text = spec.primary_file.read_text(encoding="utf-8") + f"\n- {CLARIFY_MARKER} timeout?\n"
    spec.primary_file.write_text(text, encoding="utf-8")

    results = validate_specs(cfg, tmp_path)
    assert len(results) == 1
    assert results[0].passed is True


def test_clarify_gate_blocks_unresolved_markers(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    spec = create_spec(cfg, tmp_path, kind="spec", title="Ambiguous Spec")

    text = spec.primary_file.read_text(encoding="utf-8")
    text = text.replace("status: draft", "status: clarified")
    text += f"\n- {CLARIFY_MARKER} what happens on empty input?\n"
    spec.primary_file.write_text(text, encoding="utf-8")

    results = validate_specs(cfg, tmp_path, spec_id="000001")
    assert results[0].passed is False
    assert any(i.code == "unresolved_clarification" for i in results[0].issues)


def test_clarify_marker_inside_inline_code_does_not_false_positive(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    spec = create_spec(cfg, tmp_path, kind="spec", title="Docs About Marker")

    text = spec.primary_file.read_text(encoding="utf-8")
    text = text.replace("status: draft", "status: clarified")
    text += f"\n- Documenting `{CLARIFY_MARKER}` in inline code is fine.\n"
    spec.primary_file.write_text(text, encoding="utf-8")

    results = validate_specs(cfg, tmp_path, spec_id="000001")
    assert results[0].passed is True


def test_missing_artifact_and_dead_test_link_and_required_tests(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    spec = create_spec(cfg, tmp_path, kind="spec", title="Broken Spec")

    # Remove required plan.md
    (spec.path / "plan.md").unlink()

    # Transition to done with dead test link
    text = spec.primary_file.read_text(encoding="utf-8")
    text = text.replace("status: draft", "status: done")
    text = text.replace(
        "tests:\n  required: true",
        "tests:\n  required: true\n  pytest:\n    - tests/nonexistent.py::test_fn",
    )
    spec.primary_file.write_text(text, encoding="utf-8")

    results = validate_specs(cfg, tmp_path, spec_id="000001")
    codes = {i.code for i in results[0].issues}
    assert results[0].passed is False
    assert "missing_artifact" in codes
    assert "dead_test_link" in codes


def test_done_spec_with_zero_linked_tests_fails(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    bug = create_spec(cfg, tmp_path, kind="bugfix", title="Untested Bug")
    text = bug.primary_file.read_text(encoding="utf-8").replace("status: draft", "status: done")
    bug.primary_file.write_text(text, encoding="utf-8")

    results = validate_specs(cfg, tmp_path, spec_id="BUG-0001")
    assert results[0].passed is False
    assert any(i.code == "missing_linked_tests" for i in results[0].issues)


def test_pytest_node_id_stripped_for_existing_test_file(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    test_file = tmp_path / "tests" / "test_ok.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_pass():\n    assert True\n", encoding="utf-8")

    bug = create_spec(cfg, tmp_path, kind="bugfix", title="Tested Bug")
    text = bug.primary_file.read_text(encoding="utf-8")
    text = text.replace("status: draft", "status: done")
    text = text.replace(
        "tests:\n  required: true",
        "tests:\n  required: true\n  pytest:\n    - tests/test_ok.py::test_pass",
    )
    bug.primary_file.write_text(text, encoding="utf-8")

    results = validate_specs(cfg, tmp_path, spec_id="BUG-0001")
    assert results[0].passed is True


def test_unknown_spec_id_raises_error(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    with pytest.raises(SpecError, match="not found"):
        validate_specs(cfg, tmp_path, spec_id="999999")
