from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from spechatch.cli import build_parser, run_cli
from spechatch.completion import (
    SUPPORTED_SHELLS,
    CompletionError,
    default_completion_path,
    install_completion,
    render_completion_script,
)
from spechatch.i18n import SUPPORTED_LOCALES


def _all_top_level_commands() -> list[str]:
    parser = build_parser()
    for action in parser._actions:
        if hasattr(action, "choices") and isinstance(action.choices, dict):
            return sorted(action.choices.keys())
    return []


@pytest.mark.parametrize("shell", SUPPORTED_SHELLS)
def test_render_completion_covers_all_commands_and_choices(shell: str) -> None:
    parser = build_parser()
    script = render_completion_script(parser, shell)

    for cmd in _all_top_level_commands():
        assert cmd in script, f"Command '{cmd}' missing from {shell} completion script"

    # Nested subcommands & options
    for sub in ("blueprint", "makefile", "reset-password", "transfer-superuser", "diff"):
        assert sub in script, f"Subcommand '{sub}' missing from {shell} completion script"
    expected_reveal = "-l reveal" if shell == "fish" else "--reveal"
    assert expected_reveal in script

    # Key option choices
    for locale in SUPPORTED_LOCALES:
        assert locale in script
    for phase in ("specify", "clarify", "plan", "tasks", "implement"):
        assert phase in script
    for transport in ("stdio", "streamable-http"):
        assert transport in script


def test_zsh_completion_passes_syntax_check(tmp_path: Path) -> None:
    zsh = shutil.which("zsh")
    if zsh is None:
        pytest.skip("zsh not available on PATH")

    script_file = tmp_path / "_spechatch"
    script_file.write_text(render_completion_script(build_parser(), "zsh"), encoding="utf-8")
    proc = subprocess.run([zsh, "-n", str(script_file)], capture_output=True, text=True)
    assert proc.returncode == 0, f"zsh syntax check failed:\n{proc.stderr}"


def test_bash_completion_passes_syntax_check(tmp_path: Path) -> None:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash not available on PATH")

    script_file = tmp_path / "spechatch.bash"
    script_file.write_text(render_completion_script(build_parser(), "bash"), encoding="utf-8")
    proc = subprocess.run([bash, "-n", str(script_file)], capture_output=True, text=True)
    assert proc.returncode == 0, f"bash syntax check failed:\n{proc.stderr}"


def test_unsupported_shell_raises() -> None:
    with pytest.raises(CompletionError, match="Unsupported shell"):
        render_completion_script(build_parser(), "csh")
    with pytest.raises(CompletionError, match="Unsupported shell"):
        default_completion_path("tcsh")


@pytest.mark.parametrize(
    ("shell", "expected_name"),
    [
        ("zsh", "_spechatch"),
        ("bash", "spechatch"),
        ("fish", "spechatch.fish"),
    ],
)
def test_install_completion_writes_expected_filename(
    tmp_path: Path, shell: str, expected_name: str
) -> None:
    installed = install_completion(build_parser(), shell, target_dir=tmp_path)
    assert installed == tmp_path / expected_name
    assert installed.exists()
    content = installed.read_text(encoding="utf-8")
    assert "spechatch" in content
    assert len(content) > 500


def test_cli_completion_stdout_and_install(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = run_cli(["completion", "zsh"], cwd=tmp_path)
    assert rc == 0
    out = capsys.readouterr().out
    assert out.startswith("#compdef spechatch")
    assert "compdef _spechatch spechatch" in out

    rc_install = run_cli(["completion", "fish", "--install", "--dir", str(tmp_path)], cwd=tmp_path)
    assert rc_install == 0
    install_out = capsys.readouterr().out
    assert "Installed fish completion script" in install_out
    assert (tmp_path / "spechatch.fish").exists()


def test_powershell_completion_script_and_install_prints_profile_snippet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc_stdout = run_cli(["completion", "powershell"], cwd=tmp_path)
    assert rc_stdout == 0
    script = capsys.readouterr().out
    assert "Register-ArgumentCompleter -Native -CommandName spechatch" in script
    assert "_Get-SpechatchSpecIds" in script
    assert "justfile" in script

    rc_install = run_cli(
        ["completion", "powershell", "--install", "--dir", str(tmp_path)], cwd=tmp_path
    )
    assert rc_install == 0
    installed = tmp_path / "spechatch.ps1"
    assert installed.is_file()
    out = capsys.readouterr().out
    assert "$PROFILE" in out
    assert str(installed) in out


def test_completion_chains_spec_ids_for_multi_spec_commands() -> None:
    """AC-6 (000067): chained spec commands repeat spec ID completion unless typing '-'."""
    parser = build_parser()
    zsh_script = render_completion_script(parser, "zsh")
    bash_script = render_completion_script(parser, "bash")
    ps_script = render_completion_script(parser, "powershell")

    # In zsh, multi-spec commands use '*:spec_id:_spechatch_spec_ids' while single-spec keep '1:spec_id:...'
    for cmd in ("step", "clarify", "inspect", "claim", "approve"):
        cmd_idx = zsh_script.index(f"                {cmd})")
        next_break = zsh_script.index("                    ;;", cmd_idx)
        block = zsh_script[cmd_idx:next_break]
        assert "'*:spec_id:_spechatch_spec_ids'" in block, f"zsh {cmd} should chain spec IDs"

    for single_cmd in ("promote", "revise"):
        cmd_idx = zsh_script.index(f"\n                {single_cmd})")
        next_break = zsh_script.index("                    ;;", cmd_idx)
        block = zsh_script[cmd_idx:next_break]
        assert "'1:spec_id:_spechatch_spec_ids'" in block

    # In bash, multi-spec commands check $cur == -* for flags vs _spechatch_spec_ids otherwise
    assert 'if [[ "$cur" == -* ]]; then' in bash_script

    # In PowerShell, multi-spec commands suggest spec IDs unless word starts with '-'
    assert "if ($wordToComplete -like '-*')" in ps_script


def test_completion_includes_sandbox_config_keys_and_targets_across_shells() -> None:
    """000097 (AC-5): All 4 shells complete sandbox.* config keys and sandbox --target values."""
    parser = build_parser()
    for shell in ("zsh", "bash", "fish", "powershell"):
        script = render_completion_script(parser, shell)
        for key in ("sandbox.enabled", "sandbox.targets", "sandbox.network.mode"):
            assert key in script, f"{shell} completion missing config key '{key}'"
        for target in ("claude-code", "cursor", "codex", "jetbrains", "vscode"):
            assert target in script, f"{shell} completion missing sandbox target '{target}'"
