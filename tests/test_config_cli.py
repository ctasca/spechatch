"""Tests for spechatch config CLI subcommands and config_ops helpers (Spec 000065)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli


def test_config_path_show_and_get(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-1: path, show, show --section --json, and get scalar/collection."""
    assert run_cli(["init", "--project", "cfgdemo"], cwd=tmp_path) == 0
    capsys.readouterr()

    # path
    assert run_cli(["config", "path"], cwd=tmp_path) == 0
    assert Path(capsys.readouterr().out.strip()) == tmp_path / "spechatch.project.yml"

    # show (YAML)
    assert run_cli(["config", "show"], cwd=tmp_path) == 0
    shown = capsys.readouterr().out
    assert "project: cfgdemo" in shown
    assert "compiler:" in shown

    # show --section agents.compiler --json
    assert run_cli(["config", "show", "--section", "agents.compiler", "--json"], cwd=tmp_path) == 0
    compiler_json = json.loads(capsys.readouterr().out)
    assert compiler_json["enabled"] is False
    assert compiler_json["source_dir"] == ".spechatch/agents"

    # get plain scalar
    assert run_cli(["config", "get", "locale"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "en-US"

    assert run_cli(["config", "get", "agents.compiler.enabled"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "false"

    # get collection as JSON
    assert run_cli(["config", "get", "agents.targets", "--json"], cwd=tmp_path) == 0
    assert json.loads(capsys.readouterr().out) == ["antigravity", "cursor"]


def test_config_set_scalars_lists_and_dynamic_dicts(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-2: set updates booleans, enums, lists, and dynamic dict entries atomically."""
    assert run_cli(["init", "--project", "cfgset"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert run_cli(["config", "set", "agents.compiler.enabled", "true"], cwd=tmp_path) == 0
    capsys.readouterr()
    assert run_cli(["config", "get", "agents.compiler.enabled"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "true"

    assert run_cli(["config", "set", "mode", "advisory"], cwd=tmp_path) == 0
    capsys.readouterr()
    assert run_cli(["config", "get", "mode"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "advisory"

    # Comma-separated list coercion
    assert run_cli(["config", "set", "agents.targets", "cursor,claude,windsurf"], cwd=tmp_path) == 0
    capsys.readouterr()
    assert run_cli(["config", "get", "agents.targets", "--json"], cwd=tmp_path) == 0
    assert json.loads(capsys.readouterr().out) == ["cursor", "claude", "windsurf"]

    # Dynamic dict entry: tests.runners.pytest.command
    assert (
        run_cli(
            ["config", "set", "tests.runners.pytest.command", "uv run pytest {targets}"],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    assert run_cli(["config", "get", "tests.runners.pytest.command"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "uv run pytest {targets}"


def test_config_set_rejects_typos_and_invalid_values_without_modifying_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-3: unknown keys and invalid values exit 1 and leave YAML untouched."""
    assert run_cli(["init", "--project", "cfgerr"], cwd=tmp_path) == 0
    capsys.readouterr()
    cfg_file = tmp_path / "spechatch.project.yml"
    original_bytes = cfg_file.read_bytes()

    # Typo in nested Pydantic model key
    assert run_cli(["config", "set", "agents.compiler.enbaled", "true"], cwd=tmp_path) == 1
    err = capsys.readouterr().err
    assert "Unknown configuration key 'enbaled'" in err
    assert "enabled" in err
    assert cfg_file.read_bytes() == original_bytes

    # Invalid enum value
    assert run_cli(["config", "set", "mode", "bogus"], cwd=tmp_path) == 1
    assert "Validation failed" in capsys.readouterr().err
    assert cfg_file.read_bytes() == original_bytes

    # Invalid boolean string
    assert run_cli(["config", "set", "agents.compiler.enabled", "maybe"], cwd=tmp_path) == 1
    assert "Invalid boolean value" in capsys.readouterr().err
    assert cfg_file.read_bytes() == original_bytes


def test_config_add_and_remove_list_values(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-4: add deduplicates/appends, remove deletes, and non-list keys are rejected."""
    assert run_cli(["init", "--project", "cfglist"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert (
        run_cli(["config", "add", "agents.targets", "windsurf", "cline", "windsurf"], cwd=tmp_path)
        == 0
    )
    capsys.readouterr()
    assert run_cli(["config", "get", "agents.targets", "--json"], cwd=tmp_path) == 0
    assert json.loads(capsys.readouterr().out) == ["antigravity", "cursor", "windsurf", "cline"]

    assert run_cli(["config", "remove", "agents.targets", "cursor", "cline"], cwd=tmp_path) == 0
    capsys.readouterr()
    assert run_cli(["config", "get", "agents.targets", "--json"], cwd=tmp_path) == 0
    assert json.loads(capsys.readouterr().out) == ["antigravity", "windsurf"]

    # Non-list key fails cleanly
    assert run_cli(["config", "add", "mode", "strict"], cwd=tmp_path) == 1
    assert "not a list" in capsys.readouterr().err


def test_config_unset_dynamic_optional_and_required(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-5: unset removes dynamic map entries, resets optional fields, and rejects required fields."""
    assert run_cli(["init", "--project", "cfgunset"], cwd=tmp_path) == 0
    assert (
        run_cli(
            ["config", "set", "tests.runners.pytest.command", "uv run pytest"],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()

    # Remove dynamic map entry
    assert run_cli(["config", "unset", "tests.runners.pytest"], cwd=tmp_path) == 0
    capsys.readouterr()
    assert run_cli(["config", "get", "tests.runners", "--json"], cwd=tmp_path) == 0
    assert json.loads(capsys.readouterr().out) == {}

    # Unsetting missing dynamic entry fails
    assert run_cli(["config", "unset", "tests.runners.pytest"], cwd=tmp_path) == 1
    capsys.readouterr()

    # Reset optional secret_prefix to default (None)
    assert run_cli(["config", "unset", "secret_prefix"], cwd=tmp_path) == 0
    capsys.readouterr()
    assert run_cli(["config", "get", "secret_prefix"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "null"

    # Required field cannot be unset
    cfg_file = tmp_path / "spechatch.project.yml"
    before = cfg_file.read_bytes()
    assert run_cli(["config", "unset", "project"], cwd=tmp_path) == 1
    assert "Cannot unset required configuration key 'project'" in capsys.readouterr().err
    assert cfg_file.read_bytes() == before


def test_config_dry_run_does_not_modify_disk(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-6: --dry-run validates and reports changes without writing spechatch.project.yml."""
    assert run_cli(["init", "--project", "cfgdry"], cwd=tmp_path) == 0
    capsys.readouterr()
    cfg_file = tmp_path / "spechatch.project.yml"
    before = cfg_file.read_bytes()

    assert (
        run_cli(
            ["config", "set", "agents.compiler.enabled", "true", "--dry-run", "--json"],
            cwd=tmp_path,
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["changed"] is True
    assert payload["current"] is True
    assert cfg_file.read_bytes() == before

    assert run_cli(["config", "add", "agents.targets", "claude", "--dry-run"], cwd=tmp_path) == 0
    assert "[dry-run]" in capsys.readouterr().out
    assert cfg_file.read_bytes() == before

    assert run_cli(["config", "remove", "agents.targets", "cursor", "--dry-run"], cwd=tmp_path) == 0
    assert "[dry-run]" in capsys.readouterr().out
    assert cfg_file.read_bytes() == before

    assert run_cli(["config", "unset", "secret_prefix", "--dry-run"], cwd=tmp_path) == 0
    assert "[dry-run]" in capsys.readouterr().out
    assert cfg_file.read_bytes() == before


def test_config_validate_and_manpage(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-7: validate passes on valid config, flags unknown/invalid keys, and man config works."""
    assert run_cli(["init", "--project", "cfgval"], cwd=tmp_path) == 0
    capsys.readouterr()

    # Valid config
    assert run_cli(["config", "validate", "--json"], cwd=tmp_path) == 0
    ok_res = json.loads(capsys.readouterr().out)
    assert ok_res["valid"] is True
    assert ok_res["project"] == "cfgval"
    assert ok_res["unknown_keys"] == []

    # Inject a typo key into spechatch.project.yml
    cfg_file = tmp_path / "spechatch.project.yml"
    cfg_file.write_text(
        cfg_file.read_text(encoding="utf-8") + "\nunknown_typo_key: true\n",
        encoding="utf-8",
    )
    assert run_cli(["config", "validate", "--json"], cwd=tmp_path) == 1
    bad_res = json.loads(capsys.readouterr().out)
    assert bad_res["valid"] is False
    assert "unknown_typo_key" in bad_res["unknown_keys"]

    # Manpage works
    assert run_cli(["man", "config", "--raw"], cwd=tmp_path) == 0
    assert r"spechatch\-config" in capsys.readouterr().out.lower()


def test_config_verify_live_spec_drift_and_strict_scope(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000113 (AC-5): verify.live_spec_drift and verify.strict_scope default false and toggle via CLI."""
    assert run_cli(["init", "--project", "cfgver"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert run_cli(["config", "get", "verify.live_spec_drift"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "false"

    assert run_cli(["config", "set", "verify.live_spec_drift", "true"], cwd=tmp_path) == 0
    assert run_cli(["config", "set", "verify.strict_scope", "true"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert run_cli(["config", "get", "verify.live_spec_drift"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "true"
    assert run_cli(["config", "get", "verify.strict_scope"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "true"
    assert run_cli(["config", "validate"], cwd=tmp_path) == 0


def test_config_sandbox_mutations_unset_validation_and_schema_keys(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000097 (AC-1, AC-2, AC-3, AC-4): Full spechatch config CLI support for sandbox.* keys."""
    from spechatch.config_ops import list_config_schema_keys

    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "cfgsb"], cwd=tmp_path, global_env=empty_env) == 0
    capsys.readouterr()

    # AC-4: list_config_schema_keys includes all canonical sandbox.* and sandbox.network.* keys
    keys = list_config_schema_keys()
    for expected_key in (
        "sandbox.enabled",
        "sandbox.fail_if_unavailable",
        "sandbox.writable_paths",
        "sandbox.deny_read",
        "sandbox.deny_write",
        "sandbox.network.mode",
        "sandbox.network.allowed_domains",
        "sandbox.deny_env_vars",
        "sandbox.allowed_executables",
        "sandbox.targets",
    ):
        assert expected_key in keys

    # AC-1: set, add, remove, get, show --section sandbox
    assert (
        run_cli(["config", "set", "sandbox.enabled", "true"], cwd=tmp_path, global_env=empty_env)
        == 0
    )
    assert (
        run_cli(
            ["config", "set", "sandbox.network.mode", "allowlist"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )
    assert (
        run_cli(
            ["config", "add", "sandbox.targets", "jetbrains", "claude-code"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )
    # Idempotent add
    assert (
        run_cli(
            ["config", "add", "sandbox.targets", "jetbrains"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )
    assert (
        run_cli(
            ["config", "add", "sandbox.network.allowed_domains", "pypi.org"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )
    assert (
        run_cli(
            ["config", "remove", "sandbox.targets", "claude-code"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )
    capsys.readouterr()

    assert (
        run_cli(
            ["config", "show", "--section", "sandbox", "--json"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )
    sb_json = json.loads(capsys.readouterr().out)
    assert sb_json["enabled"] is True
    assert sb_json["targets"] == ["jetbrains"]
    assert sb_json["network"]["mode"] == "allowlist"
    assert sb_json["network"]["allowed_domains"] == ["pypi.org"]

    # AC-2: unset resets nested sandbox fields back to schema defaults
    assert (
        run_cli(["config", "unset", "sandbox.network.mode"], cwd=tmp_path, global_env=empty_env)
        == 0
    )
    assert run_cli(["config", "unset", "sandbox.enabled"], cwd=tmp_path, global_env=empty_env) == 0
    capsys.readouterr()
    assert (
        run_cli(["config", "get", "sandbox.network.mode"], cwd=tmp_path, global_env=empty_env) == 0
    )
    assert capsys.readouterr().out.strip() == "none"
    assert run_cli(["config", "get", "sandbox.enabled"], cwd=tmp_path, global_env=empty_env) == 0
    assert capsys.readouterr().out.strip() == "false"
    assert run_cli(["config", "validate"], cwd=tmp_path, global_env=empty_env) == 0
    capsys.readouterr()

    # AC-3: Invalid target, invalid network mode, non-list add, and unknown key all exit 1 without mutating file
    cfg_file = tmp_path / "spechatch.project.yml"
    before = cfg_file.read_bytes()

    assert (
        run_cli(["config", "add", "sandbox.targets", "bogus"], cwd=tmp_path, global_env=empty_env)
        == 1
    )
    assert capsys.readouterr().err
    assert (
        run_cli(
            ["config", "set", "sandbox.network.mode", "invalid"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 1
    )
    assert capsys.readouterr().err
    assert (
        run_cli(["config", "add", "sandbox.enabled", "true"], cwd=tmp_path, global_env=empty_env)
        == 1
    )
    assert "not a list" in capsys.readouterr().err.lower()
    assert (
        run_cli(
            ["config", "set", "sandbox.unknown_key", "true"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 1
    )
    assert capsys.readouterr().err
    assert cfg_file.read_bytes() == before

    # Unknown nested sandbox key in YAML is caught by `config validate`
    raw_yaml = cfg_file.read_text(encoding="utf-8")
    cfg_file.write_text(
        raw_yaml.replace("sandbox:\n", "sandbox:\n  extra_field: true\n", 1),
        encoding="utf-8",
    )
    assert run_cli(["config", "validate", "--json"], cwd=tmp_path, global_env=empty_env) == 1
    val_json = json.loads(capsys.readouterr().out)
    assert val_json["valid"] is False
    assert "sandbox.extra_field" in val_json["unknown_keys"]
