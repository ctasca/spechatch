"""Tests for configurable default author handle (`SPECHATCH_AUTHOR`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.settings import load_settings
from spechatch.specs import parse_frontmatter


def test_settings_loads_author_with_layer_and_prefix_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SPECHATCH_AUTHOR", raising=False)
    monkeypatch.delenv("SPECHATCH_DEMO_AUTHOR", raising=False)

    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0

    global_env = tmp_path / "global.env"
    global_env.write_text(
        "SPECHATCH_AUTHOR=global-user\nSPECHATCH_DEMO_AUTHOR=prefixed-global\n",
        encoding="utf-8",
    )
    assert load_settings(cwd=tmp_path, global_env=global_env).author == "prefixed-global"

    local_env = tmp_path / ".spechatch" / ".env"
    local_env.parent.mkdir(parents=True, exist_ok=True)
    local_env.write_text("SPECHATCH_AUTHOR=local-user\n", encoding="utf-8")
    assert load_settings(cwd=tmp_path, global_env=global_env).author == "local-user"

    monkeypatch.setenv("SPECHATCH_AUTHOR", "env-user")
    assert load_settings(cwd=tmp_path, global_env=global_env).author == "env-user"


def test_cli_new_uses_spechatch_author_and_allows_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    global_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path, global_env=global_env) == 0

    # 1. SPECHATCH_AUTHOR auto-populates authors:
    monkeypatch.setenv("SPECHATCH_AUTHOR", "ctasca")
    assert run_cli(["new", "spec", "Default Author Spec"], cwd=tmp_path, global_env=global_env) == 0
    fm1, _ = parse_frontmatter(
        (tmp_path / "specs" / "000001-default-author-spec" / "specification.md").read_text(
            encoding="utf-8"
        )
    )
    assert fm1 is not None
    assert fm1["authors"] == ["ctasca"]

    # 2. Explicit --author overrides SPECHATCH_AUTHOR
    assert (
        run_cli(
            ["new", "bugfix", "Explicit Author Bug", "--author", "alice"],
            cwd=tmp_path,
            global_env=global_env,
        )
        == 0
    )
    fm2, _ = parse_frontmatter(
        (tmp_path / "specs" / "bugfixes" / "BUG-0001-explicit-author-bug.md").read_text(
            encoding="utf-8"
        )
    )
    assert fm2 is not None
    assert fm2["authors"] == ["alice"]

    # 3. Whitespace-only SPECHATCH_AUTHOR omits authors:
    monkeypatch.setenv("SPECHATCH_AUTHOR", "   ")
    assert run_cli(["new", "hotfix", "No Author HF"], cwd=tmp_path, global_env=global_env) == 0
    fm3, _ = parse_frontmatter(
        (tmp_path / "specs" / "hotfixes" / "HF-0001-no-author-hf.md").read_text(encoding="utf-8")
    )
    assert fm3 is not None
    assert "authors" not in fm3


def test_mcp_new_spec_inherits_spechatch_author_and_allows_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    global_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path, global_env=global_env) == 0

    monkeypatch.setenv("SPECHATCH_AUTHOR", "ctasca")
    toolset = SpechatchMCPToolset(tmp_path, global_env=global_env)

    res1 = toolset.new_spec(kind="spec", title="MCP Inherited Author")
    assert res1["id"] == "000001"
    fm1, _ = parse_frontmatter(
        (tmp_path / "specs" / "000001-mcp-inherited-author" / "specification.md").read_text(
            encoding="utf-8"
        )
    )
    assert fm1 is not None
    assert fm1["authors"] == ["ctasca"]

    res2 = toolset.new_spec(kind="spec", title="MCP Explicit Author", author="bob")
    assert res2["id"] == "000002"
    fm2, _ = parse_frontmatter(
        (tmp_path / "specs" / "000002-mcp-explicit-author" / "specification.md").read_text(
            encoding="utf-8"
        )
    )
    assert fm2 is not None
    assert fm2["authors"] == ["bob"]


def test_man_raw_documents_spechatch_author(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(["man", "--raw"]) == 0
    out = capsys.readouterr().out
    assert "SPECHATCH_AUTHOR" in out
