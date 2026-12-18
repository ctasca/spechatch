"""Tests for `spechatch create makefile` and `src/spechatch/makefile_gen.py`."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.makefile_gen import (
    MANAGED_BEGIN,
    MANAGED_END,
    MakefileGenError,
    create_makefile,
    detect_spechatch_runner,
)


def test_detect_runner_uv_vs_plain(tmp_path: Path) -> None:
    assert detect_spechatch_runner(tmp_path) == "spechatch"
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
    (tmp_path / "uv.lock").write_text("", encoding="utf-8")
    assert detect_spechatch_runner(tmp_path) == "uv run spechatch"


def test_create_makefile_standalone_and_dir_and_local_only(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. Default root Makefile
    rc = run_cli(["create", "makefile"], cwd=tmp_path)
    assert rc == 0
    assert "Makefile created at Makefile" in capsys.readouterr().out

    mk = tmp_path / "Makefile"
    text = mk.read_text(encoding="utf-8")
    assert MANAGED_BEGIN in text
    assert MANAGED_END in text
    assert "SPECHATCH ?= spechatch" in text
    assert "sh-help:" in text
    assert "sh-roadmap:" in text
    assert "sh-ping:" in text
    # Verify real TAB indentation on recipes
    assert "\t$(SPECHATCH) test $(ARGS)" in text

    # 2. Refuses overwrite without --force or --append
    rc_dup = run_cli(["create", "makefile"], cwd=tmp_path)
    assert rc_dup == 1
    assert "--append" in capsys.readouterr().err

    # 3. --dir + --local-only + --runner creates nested directory and omits incubator targets
    rc_dir = run_cli(
        [
            "create",
            "makefile",
            "--dir",
            "makefiles",
            "--output",
            "Makefile.spechatch",
            "--local-only",
            "--runner",
            "uv run --all-extras spechatch",
        ],
        cwd=tmp_path,
    )
    assert rc_dir == 0
    sub_mk = tmp_path / "makefiles" / "Makefile.spechatch"
    assert sub_mk.is_file()
    sub_text = sub_mk.read_text(encoding="utf-8")
    assert "SPECHATCH ?= uv run --all-extras spechatch" in sub_text
    assert "sh-verify:" in sub_text
    assert "sh-ping:" not in sub_text
    assert "sh-serve:" not in sub_text

    # 4. Live `make sh-help` execution when `make` is installed
    if shutil.which("make"):
        proc = subprocess.run(
            ["make", "-f", str(mk), "sh-help"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0
        assert "Local SDD Shortcuts:" in proc.stdout
        assert "Incubator & Team Shortcuts:" in proc.stdout


def test_create_makefile_append_idempotent_and_malformed_markers(tmp_path: Path) -> None:
    mk = tmp_path / "Makefile"
    mk.write_text(".PHONY: build\nbuild:\n\t@echo building\n", encoding="utf-8")

    # Append preserves existing targets
    out_path, action = create_makefile(tmp_path, append=True, runner="uv run spechatch")
    assert out_path == mk
    assert action == "appended"
    content1 = mk.read_text(encoding="utf-8")
    assert "build:\n\t@echo building" in content1
    assert content1.count(MANAGED_BEGIN) == 1
    assert "SPECHATCH ?= uv run spechatch" in content1

    # Second append updates in place without duplicating markers
    _, action2 = create_makefile(tmp_path, append=True, runner="spechatch", include_incubator=False)
    assert action2 == "updated"
    content2 = mk.read_text(encoding="utf-8")
    assert "build:\n\t@echo building" in content2
    assert content2.count(MANAGED_BEGIN) == 1
    assert "SPECHATCH ?= spechatch" in content2
    assert "sh-serve:" not in content2

    # Malformed marker raises MakefileGenError
    mk.write_text(f"custom:\n\t@true\n{MANAGED_BEGIN}\n# missing end\n", encoding="utf-8")
    with pytest.raises(MakefileGenError, match="Malformed spechatch managed markers"):
        create_makefile(tmp_path, append=True)


def test_create_makefile_includes_synced_v095_shortcuts_and_flags(tmp_path: Path) -> None:
    """000103 (AC-1): Generated Makefile includes all synced Local SDD targets and flags."""
    out_path, action = create_makefile(tmp_path, runner="uv run spechatch")
    assert action == "created"
    text = out_path.read_text(encoding="utf-8")

    expected_targets = [
        "sh-setup-summarize",
        "sh-hatch",
        "sh-clarify",
        "sh-inspect",
        "sh-promote",
        "sh-status",
        "sh-understand",
        "sh-ask",
        "sh-decisions",
        "sh-security",
        "sh-security-scan",
        "sh-sandbox",
        "sh-roadmap-summarize",
        "sh-changelog",
        "sh-version",
        "sh-version-bump",
        "sh-ci-summary",
        "sh-resolve",
        "sh-config",
    ]
    for target in expected_targets:
        assert f"{target}:" in text
        assert f"make {target}" in text
        assert f" {target}" in text.splitlines()[4]  # .PHONY line

    assert "$(if $(TOKENS),--tokens,)" in text
    assert "$(if $(LOCAL),--local,)" in text
    assert "$(if $(AUTH),--auth,)" in text
    assert "\t$(SPECHATCH) sandbox compile" in text
    assert '\t$(SPECHATCH) ask "$(Q)"' in text
