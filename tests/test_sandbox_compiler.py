"""Tests for canonical sandbox policy schema and multi-IDE compiler (E-0007 / spec 000096)."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import (
    SandboxNetworkConfig,
    SandboxPolicyConfig,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.sandbox import (
    SandboxError,
    compile_sandbox_policies,
    list_sandbox_targets,
)


def _init_repo_with_sandbox(
    tmp_path: Path,
    *,
    enabled: bool = True,
    targets: list[str] | None = None,
    allowed_domains: list[str] | None = None,
    network_mode: str = "allowlist",
    deny_env_vars: list[str] | None = None,
    allowed_executables: list[str] | None = None,
    writable_paths: list[str] | None = None,
) -> Path:
    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "sbdemo"], cwd=tmp_path, global_env=empty_env) == 0
    cfg_path = tmp_path / "spechatch.project.yml"
    cfg = load_project_config(cfg_path)
    cfg.sandbox = SandboxPolicyConfig(
        enabled=enabled,
        fail_if_unavailable=True,
        writable_paths=writable_paths if writable_paths is not None else [".", "/tmp/build"],
        network=SandboxNetworkConfig(
            mode=network_mode,  # type: ignore[arg-type]
            allowed_domains=allowed_domains
            if allowed_domains is not None
            else ["pypi.org", "github.com"],
        ),
        deny_env_vars=deny_env_vars if deny_env_vars is not None else ["AWS_SECRET_ACCESS_KEY"],
        allowed_executables=allowed_executables
        if allowed_executables is not None
        else ["make test", "uv run pytest"],
        targets=(
            targets  # type: ignore[arg-type]
            if targets is not None
            else ["claude-code", "cursor", "codex", "jetbrains", "vscode"]
        ),
    )
    cfg_path.write_text(render_project_config_yaml(cfg), encoding="utf-8")
    return tmp_path


def test_default_sandbox_config_backward_compatibility(tmp_path: Path) -> None:
    """000096 (AC-1): Projects without `sandbox:` load cleanly with safe defaults."""
    cfg_path = tmp_path / "spechatch.project.yml"
    cfg_path.write_text("schema_version: 1\nproject: legacy\n", encoding="utf-8")

    cfg = load_project_config(cfg_path)
    assert cfg.sandbox.enabled is False
    assert cfg.sandbox.fail_if_unavailable is True
    assert cfg.sandbox.targets == []
    assert cfg.sandbox.writable_paths == ["."]
    assert cfg.sandbox.network.mode == "none"
    assert "~/.config/spechatch/.env" in cfg.sandbox.deny_read
    assert ".spechatch/.env" in cfg.sandbox.deny_read
    assert "~/.config/spechatch/secrets.env" not in cfg.sandbox.deny_read
    assert ".env" in cfg.sandbox.deny_read
    assert "~/.ssh" in cfg.sandbox.deny_read
    assert "~/.aws" in cfg.sandbox.deny_read


def test_compile_all_five_targets_and_warnings(tmp_path: Path) -> None:
    """000096 (AC-2): Compiles valid configs for all 5 IDE targets without touching global home."""
    repo = _init_repo_with_sandbox(tmp_path)
    cfg = load_project_config(repo / "spechatch.project.yml")
    fake_home = tmp_path / "fake_home"

    report = compile_sandbox_policies(cfg, repo, home_dir=fake_home)
    assert report.enabled is True
    assert report.targets == ["claude-code", "cursor", "codex", "jetbrains", "vscode"]
    assert len(report.files) == 5
    assert all(f.action == "create" for f in report.files)
    assert all(not f.global_scope for f in report.files)
    assert not (fake_home / ".junie" / "allowlist.json").exists()

    # 1. Claude Code
    claude = json.loads((repo / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert claude["sandbox"]["enabled"] is True
    assert claude["sandbox"]["failIfUnavailable"] is True
    assert claude["sandbox"]["network"]["allowedDomains"] == ["pypi.org", "github.com"]
    assert claude["sandbox"]["network"]["strictAllowlist"] is True
    assert claude["sandbox"]["credentials"]["envVars"]["DENY"] == ["AWS_SECRET_ACCESS_KEY"]
    assert "~/.config/spechatch/.env" in claude["sandbox"]["filesystem"]["denyRead"]
    assert ".spechatch/.env" in claude["sandbox"]["filesystem"]["denyRead"]
    assert "~/.config/spechatch/secrets.env" not in claude["sandbox"]["filesystem"]["denyRead"]

    # 2. Cursor
    cursor = json.loads((repo / ".cursor" / "sandbox.json").read_text(encoding="utf-8"))
    assert cursor["type"] == "workspace_readwrite"
    assert cursor["additionalReadwritePaths"] == ["/tmp/build"]
    assert cursor["readBoundary"] == "workspace"

    # 3. Codex CLI
    codex = tomllib.loads((repo / ".codex" / "config.toml").read_text(encoding="utf-8"))
    assert codex["sandbox_mode"] == "workspace-write"
    assert codex["sandbox_workspace_write"]["network_access"] is False
    assert codex["sandbox_workspace_write"]["writable_roots"] == [".", "/tmp/build"]

    # 4. JetBrains .aiignore
    aiignore = (repo / ".aiignore").read_text(encoding="utf-8")
    assert "# spechatch:sandbox:start" in aiignore
    assert ".spechatch/.env" in aiignore
    assert ".env" in aiignore
    assert ".env.*" in aiignore
    assert "~/.ssh" not in aiignore  # home paths skipped for workspace-relative .aiignore

    # 5. VS Code
    vscode = json.loads((repo / ".vscode" / "settings.json").read_text(encoding="utf-8"))
    assert vscode["chat.tools.terminal.autoApprove"]["make test"] is True
    assert vscode["chat.tools.terminal.autoApprove"]["uv run pytest"] is True

    # Capability warnings emitted for unsupported fields
    joined_warnings = "\n".join(report.warnings)
    assert "cursor:" in joined_warnings
    assert "codex:" in joined_warnings
    assert "jetbrains:" in joined_warnings
    assert "vscode:" in joined_warnings


def test_non_destructive_merge_preserves_user_keys_and_sections(tmp_path: Path) -> None:
    """000096 (AC-3): Existing unrelated keys, TOML tables, and .aiignore lines are preserved."""
    repo = _init_repo_with_sandbox(tmp_path)

    # Pre-seed user configs
    (repo / ".claude").mkdir(parents=True, exist_ok=True)
    (repo / ".claude" / "settings.json").write_text(
        json.dumps({"theme": "dark", "permissions": {"allow": ["Read"]}}, indent=2) + "\n",
        encoding="utf-8",
    )
    (repo / ".codex").mkdir(parents=True, exist_ok=True)
    (repo / ".codex" / "config.toml").write_text(
        'model = "gpt-5.5"\napproval_policy = "on-request"\n\n[mcp_servers.spechatch]\ncommand = "spechatch"\n',
        encoding="utf-8",
    )
    (repo / ".aiignore").write_text("custom-secrets/\n*.pem\n", encoding="utf-8")
    (repo / ".vscode").mkdir(parents=True, exist_ok=True)
    (repo / ".vscode" / "settings.json").write_text(
        json.dumps({"editor.formatOnSave": True}, indent=2) + "\n",
        encoding="utf-8",
    )

    cfg = load_project_config(repo / "spechatch.project.yml")
    compile_sandbox_policies(cfg, repo)

    claude = json.loads((repo / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert claude["theme"] == "dark"
    assert claude["permissions"] == {"allow": ["Read"]}
    assert claude["sandbox"]["enabled"] is True

    codex = tomllib.loads((repo / ".codex" / "config.toml").read_text(encoding="utf-8"))
    assert codex["model"] == "gpt-5.5"
    assert codex["approval_policy"] == "on-request"
    assert codex["mcp_servers"]["spechatch"]["command"] == "spechatch"
    assert codex["sandbox_mode"] == "workspace-write"

    aiignore = (repo / ".aiignore").read_text(encoding="utf-8")
    assert "custom-secrets/" in aiignore
    assert "*.pem" in aiignore
    assert "# spechatch:sandbox:start" in aiignore

    vscode = json.loads((repo / ".vscode" / "settings.json").read_text(encoding="utf-8"))
    assert vscode["editor.formatOnSave"] is True
    assert vscode["chat.tools.terminal.autoApprove"]["make test"] is True


def test_idempotency_dry_run_and_check_drift_cli(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000096 (AC-4): --dry-run writes nothing; --check exits 0 when clean and 1 on drift."""
    repo = _init_repo_with_sandbox(tmp_path, targets=["claude-code", "cursor"])
    empty_env = tmp_path / "empty.env"
    capsys.readouterr()

    # --dry-run does not create files
    assert run_cli(["sandbox", "compile", "--dry-run"], cwd=repo, global_env=empty_env) == 0
    assert not (repo / ".claude" / "settings.json").exists()
    assert not (repo / ".cursor" / "sandbox.json").exists()
    out_dry = capsys.readouterr().out
    assert "would_create" in out_dry

    # --check before compile detects drift -> exit 1
    assert run_cli(["sandbox", "compile", "--check"], cwd=repo, global_env=empty_env) == 1
    assert "drift" in capsys.readouterr().err.lower()

    # Real compile via `sync` alias
    assert run_cli(["sandbox", "sync"], cwd=repo, global_env=empty_env) == 0
    assert (repo / ".claude" / "settings.json").is_file()
    assert (repo / ".cursor" / "sandbox.json").is_file()
    capsys.readouterr()

    # --check after compile -> exit 0 (idempotent)
    assert run_cli(["sandbox", "compile", "--check", "--json"], cwd=repo, global_env=empty_env) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["drift_count"] == 0
    assert all(f["action"] == "unchanged" for f in payload["files"])

    # Introduce drift -> --check exits 1
    (repo / ".cursor" / "sandbox.json").write_text('{"type": "insecure_none"}\n', encoding="utf-8")
    assert run_cli(["sandbox", "compile", "--check"], cwd=repo, global_env=empty_env) == 1


def test_jetbrains_global_junie_allowlist_opt_in(tmp_path: Path) -> None:
    """000096 (AC-5): ~/.junie/allowlist.json is only touched when include_global=True."""
    repo = _init_repo_with_sandbox(
        tmp_path,
        targets=["jetbrains"],
        allowed_executables=["make test", "uv run pytest"],
    )
    cfg = load_project_config(repo / "spechatch.project.yml")
    fake_home = tmp_path / "home"
    junie_file = fake_home / ".junie" / "allowlist.json"

    # Without include_global -> never writes to fake_home
    rep_local = compile_sandbox_policies(cfg, repo, include_global=False, home_dir=fake_home)
    assert len(rep_local.files) == 1
    assert not junie_file.exists()

    # Pre-seed user rule in fake_home/.junie/allowlist.json to verify non-destructive merge
    junie_file.parent.mkdir(parents=True, exist_ok=True)
    junie_file.write_text(
        json.dumps(
            {
                "defaultBehavior": "ask",
                "rules": {
                    "fileEditing": {"rules": [{"prefix": "src/", "action": "allow"}]},
                    "executables": {
                        "rules": [{"pattern": "^\\Qgit status\\E$", "action": "allow"}]
                    },
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    rep_global = compile_sandbox_policies(cfg, repo, include_global=True, home_dir=fake_home)
    assert len(rep_global.files) == 2
    assert any(f.global_scope for f in rep_global.files)

    merged = json.loads(junie_file.read_text(encoding="utf-8"))
    assert merged["rules"]["fileEditing"]["rules"] == [{"prefix": "src/", "action": "allow"}]
    patterns = [r["pattern"] for r in merged["rules"]["executables"]["rules"]]
    assert "^\\Qgit status\\E$" in patterns
    assert "^\\Qmake test\\E$" in patterns
    assert "^\\Quv run pytest\\E$" in patterns
    assert merged["rules"]["readSecretFile"] == {"rules": []}


def test_error_handling_and_targets_command(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000096 (AC-6): Unknown targets, malformed JSON/TOML, disabled sandbox, and `sandbox targets`."""
    repo = _init_repo_with_sandbox(tmp_path, enabled=False, targets=[])
    empty_env = tmp_path / "empty.env"
    capsys.readouterr()

    # Disabled sandbox with no --target exits 0 with informational notice and writes 0 files
    assert run_cli(["sandbox", "compile"], cwd=repo, global_env=empty_env) == 0
    assert "disabled" in capsys.readouterr().out.lower()

    # Unknown --target fails with exit 1
    assert run_cli(["sandbox", "compile", "--target", "bogus"], cwd=repo, global_env=empty_env) == 1
    assert "Unknown sandbox target" in capsys.readouterr().err

    # Malformed JSON in .claude/settings.json raises SandboxError without truncating file
    (repo / ".claude").mkdir(parents=True, exist_ok=True)
    bad_json = "{not valid json"
    (repo / ".claude" / "settings.json").write_text(bad_json, encoding="utf-8")
    cfg = load_project_config(repo / "spechatch.project.yml")
    with pytest.raises(SandboxError, match="Malformed JSON"):
        compile_sandbox_policies(cfg, repo, targets=["claude-code"])
    assert (repo / ".claude" / "settings.json").read_text(encoding="utf-8") == bad_json

    # Malformed TOML in .codex/config.toml raises SandboxError without truncating file
    (repo / ".codex").mkdir(parents=True, exist_ok=True)
    bad_toml = "sandbox_mode = [unterminated"
    (repo / ".codex" / "config.toml").write_text(bad_toml, encoding="utf-8")
    with pytest.raises(SandboxError, match="Malformed TOML"):
        compile_sandbox_policies(cfg, repo, targets=["codex"])
    assert (repo / ".codex" / "config.toml").read_text(encoding="utf-8") == bad_toml

    # `spechatch sandbox targets --json` lists all 5 adapters
    assert run_cli(["sandbox", "targets", "--json"], cwd=repo, global_env=empty_env) == 0
    targets_json = json.loads(capsys.readouterr().out)
    assert [t["target"] for t in targets_json["targets"]] == [
        t.target for t in list_sandbox_targets()
    ]
    assert len(targets_json["targets"]) == 5
