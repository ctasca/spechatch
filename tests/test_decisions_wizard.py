"""Tests for Spec 000076 — Interactive decision wizard, ?keyword scope picker & shell completion."""

from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import build_parser, run_cli
from spechatch.completion import render_completion_script
from spechatch.config import load_project_config
from spechatch.decisions_wizard import run_decision_wizard, search_repo_paths
from spechatch.specs import discover_specs


def _bootstrap_repo(tmp_path: Path) -> Path:
    assert run_cli(["init", "--project", "demo-wiz"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Auth Service"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Payments Engine"], cwd=tmp_path) == 0
    (tmp_path / "src" / "auth").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "payments").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "auth" / "oidc.py").write_text("# oidc\n", encoding="utf-8")
    (tmp_path / "src" / "payments" / "idempotency.py").write_text("# idem\n", encoding="utf-8")
    return tmp_path


def test_wizard_keyword_search_live_preview_and_zero_match_discard_or_keep(
    tmp_path: Path,
) -> None:
    """AC-1 & AC-2: Wizard collects fields, supports ?keyword numbered pick, and previews globs."""
    _bootstrap_repo(tmp_path)
    config = load_project_config(tmp_path / "spechatch.project.yml")
    specs, _ = discover_specs(config, tmp_path)

    # Verify repo search helper
    found = search_repo_paths(tmp_path, "oidc")
    assert "src/auth/oidc.py" in found

    answers = iter(
        [
            "In-memory idempotency keys",  # choice
            "Redis, Memcached",  # rejected
            "Keep local CLI dependency-free",  # reason
            "?Payments",  # spec keyword search
            "1",  # pick Payments Engine (000002)
            "?oidc",  # scope keyword search
            "1",  # pick src/auth/oidc.py
            "src/does_not_exist/**",  # 0-match typo
            "n",  # discard typo
            "src/future/**",  # 0-match intentional future path
            "y",  # keep anyway
            "src/payments/**",  # valid glob
            "",  # done with scope
            "y",  # confirm
        ]
    )
    output_lines: list[str] = []

    result = run_decision_wizard(
        tmp_path,
        specs,
        input_fn=lambda _prompt: next(answers),
        output_fn=output_lines.append,
        enable_readline=False,
    )

    assert result.confirmed is True
    assert result.choice == "In-memory idempotency keys"
    assert result.rejected == ["Redis", "Memcached"]
    assert result.reason == "Keep local CLI dependency-free"
    assert result.specs == ["000002"]
    assert "src/auth/oidc.py" in result.scope
    assert "src/payments/**" in result.scope
    assert "src/future/**" in result.scope
    assert "src/does_not_exist/**" not in result.scope

    joined = "\n".join(output_lines)
    assert "Matches 1 file(s): src/payments/idempotency.py" in joined
    assert "Discarded 'src/does_not_exist/**'" in joined
    assert "Kept 'src/future/**'" in joined


def test_cli_decisions_add_interactive_flag_and_non_tty_fail_fast(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-1 & AC-3: CLI -i creates standalone decision; non-TTY without flags fails fast."""
    _bootstrap_repo(tmp_path)

    # AC-3: Non-TTY without --choice/--reason fails cleanly with exit 1
    rc_fail = run_cli(["decisions", "add"], cwd=tmp_path)
    assert rc_fail == 1
    assert "--choice and --reason are required" in capsys.readouterr().err

    # AC-1: CLI -i end-to-end creates DEC-0001 standalone file
    answers = iter(
        [
            "Use pydantic-settings",
            "os.getenv",
            "Typed config validation",
            "000001",
            "src/auth/**",
            "",
            "y",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    rc_ok = run_cli(["decisions", "add", "-i", "--local"], cwd=tmp_path)
    assert rc_ok == 0
    out = capsys.readouterr().out
    assert "Created decision DEC-0001" in out
    assert len(list((tmp_path / "specs" / "decisions").glob("DEC-0001-*.md"))) == 1


def test_shell_completions_include_decision_ids_specs_and_scope_paths() -> None:
    """AC-4: Generated shell completion scripts wire decision_id, --specs, --by, and --scope."""
    parser = build_parser()

    zsh = render_completion_script(parser, "zsh")
    assert "_spechatch_decision_ids" in zsh
    assert ":file:_files" in zsh
    assert "--scope" in zsh
    assert "--by" in zsh

    bash = render_completion_script(parser, "bash")
    assert "_spechatch_decision_ids" in bash
    assert "--scope" in bash
    assert "--specs" in bash
    assert "--by)" in bash

    fish = render_completion_script(parser, "fish")
    assert "function __spechatch_decision_ids" in fish

    ps = render_completion_script(parser, "powershell")
    assert "function _Get-SpechatchDecisionIds" in ps
    assert "$prev -eq '--by'" in ps
