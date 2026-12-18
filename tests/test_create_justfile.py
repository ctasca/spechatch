from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.justfile_gen import JustfileGenError, create_justfile
from spechatch.makefile_gen import MANAGED_BEGIN, MANAGED_END


def test_create_justfile_fresh_and_idempotent(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")

    path, action, content = create_justfile(tmp_path)
    assert action == "created"
    assert path == (tmp_path / "justfile").resolve()
    assert 'set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]' in content
    assert 'spechatch := "uv run spechatch"' in content
    assert "sh-verify *args:" in content
    assert "sh-doctor *args:" in content
    assert b"\r\n" not in path.read_bytes()

    # Second run is idempotent ('unchanged')
    _, action2, _ = create_justfile(tmp_path)
    assert action2 == "unchanged"


def test_create_justfile_append_preserves_custom_recipes_and_updates_block(tmp_path: Path) -> None:
    jf = tmp_path / "justfile"
    jf.write_text("build:\n    echo building\n", encoding="utf-8", newline="\n")

    # Without --append or --force raises
    with pytest.raises(JustfileGenError, match="already exists"):
        create_justfile(tmp_path)

    _, action, _ = create_justfile(tmp_path, append=True, include_incubator=False)
    assert action == "appended"
    text = jf.read_text(encoding="utf-8")
    assert "build:\n    echo building" in text
    assert MANAGED_BEGIN in text and MANAGED_END in text
    assert "sh-serve" not in text

    # Updating the managed block preserves custom recipes and updates in place
    _, action2, _ = create_justfile(tmp_path, append=True, include_incubator=True)
    assert action2 == "updated"
    text2 = jf.read_text(encoding="utf-8")
    assert "build:\n    echo building" in text2
    assert "sh-serve *args:" in text2
    assert text2.count(MANAGED_BEGIN) == 1


def test_cli_create_justfile_dry_run_and_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc_dry = run_cli(["create", "justfile", "--dry-run"], cwd=tmp_path)
    assert rc_dry == 0
    out_dry = capsys.readouterr().out
    assert "[dry-run]" in out_dry
    assert not (tmp_path / "justfile").exists()

    rc = run_cli(["create", "justfile"], cwd=tmp_path)
    assert rc == 0
    assert (tmp_path / "justfile").is_file()
    out = capsys.readouterr().out
    assert "just sh-help" in out


def test_create_justfile_includes_synced_v095_recipes_and_local_only(tmp_path: Path) -> None:
    """000103 (AC-2): Generated justfile includes all synced Local SDD recipes."""
    _, action, content = create_justfile(tmp_path, include_incubator=False)
    assert action == "created"

    expected_recipes = [
        "sh-setup-summarize *args:",
        "sh-hatch *args:",
        "sh-clarify id *args:",
        "sh-inspect *args:",
        "sh-promote id *args:",
        "sh-status *args:",
        "sh-understand id *args:",
        "sh-ask question *args:",
        "sh-decisions *args:",
        "sh-security *args:",
        "sh-security-scan *args:",
        "sh-sandbox *args:",
        "sh-roadmap-summarize *args:",
        "sh-changelog *args:",
        "sh-version *args:",
        "sh-version-bump part='patch' *args:",
        "sh-ci-summary *args:",
        "sh-resolve *args:",
        "sh-config *args:",
    ]
    for recipe in expected_recipes:
        assert recipe in content
    assert "sh-serve" not in content
    assert "sh-epic" not in content
