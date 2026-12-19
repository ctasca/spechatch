from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.secrets import local_secrets_path, put_secret
from spechatch.setup_summary import sanitize_url_host


def _init_repo_with_wizard(tmp_path: Path) -> tuple[Path, Path]:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "acme-core"\nversion = "1.2.3"\n',
        encoding="utf-8",
    )
    (tmp_path / "Makefile").write_text("test:\n\tpytest\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    global_env = tmp_path / "global.env"
    assert run_cli(["setup", "--yes"], cwd=tmp_path, global_env=global_env) == 0
    assert run_cli(["install-hooks"], cwd=tmp_path, global_env=global_env) == 0
    return tmp_path, global_env


def test_setup_summarize_text_markdown_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, global_env = _init_repo_with_wizard(tmp_path)
    capsys.readouterr()  # clear wizard output

    # Text format
    assert run_cli(["setup", "summarize", "--format", "text"], cwd=repo, global_env=global_env) == 0
    text_out = capsys.readouterr().out
    assert "SpecHatch Setup Summary — acme-core v1.2.3" in text_out
    assert "spechatch.project.yml" in text_out
    assert "installed (managed pre-commit)" in text_out
    assert '"spechatch"' in text_out

    # Markdown format
    assert (
        run_cli(["setup", "summarize", "--format", "markdown"], cwd=repo, global_env=global_env)
        == 0
    )
    md_out = capsys.readouterr().out
    assert "# SpecHatch Setup Summary — `acme-core`" in md_out
    assert "## MCP Configuration (`--profile full`)" in md_out

    # JSON format
    assert run_cli(["setup", "summarize", "--format", "json"], cwd=repo, global_env=global_env) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project"] == "acme-core"
    assert payload["version"] == "1.2.3"
    assert payload["initialized"] is True
    assert payload["constitution_present"] is True
    assert payload["git_hook_installed"] is True
    assert payload["mcp_profile"] == "full"
    assert "Python" in payload["detected_languages"]


def test_setup_summarize_never_leaks_secrets_or_db_credentials(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, global_env = _init_repo_with_wizard(tmp_path)
    capsys.readouterr()

    secret_api_key = "shk_super_secret_key_999888777"
    secret_db_url = "postgresql://dbadmin:UltraSecretPass!@db.internal.example:5432/prod"
    secret_admin_pw = "AdminRootSecretPass!"
    credentialed_url = "https://incuser:IncPass123@incubator.example.com:8443/api?token=leak"

    env_path = local_secrets_path(repo)
    put_secret("URL", credentialed_url, path=env_path)
    put_secret("API_KEY", secret_api_key, path=env_path)
    put_secret("DATABASE_URL", secret_db_url, path=env_path)
    put_secret("ADMIN_PASSWORD", secret_admin_pw, path=env_path)
    put_secret("INCUBATOR_AUTO_SYNC", "true", path=env_path)

    for fmt in ("text", "markdown", "json"):
        rc = run_cli(["setup", "summarize", "--format", fmt], cwd=repo, global_env=global_env)
        assert rc == 0
        out = capsys.readouterr().out
        for forbidden in (
            secret_api_key,
            "UltraSecretPass!",
            "dbadmin",
            secret_admin_pw,
            "IncPass123",
            "incuser",
            "token=leak",
        ):
            assert forbidden not in out, f"Secret '{forbidden}' leaked in {fmt} output!"

        if fmt == "text":
            inc_lines = [line for line in out.splitlines() if line.startswith("Incubator:")]
            assert inc_lines == [
                "Incubator:     configured (host=https://incubator.example.com:8443, "
                "auto_sync=True, api_key=set, database_url=set)"
            ]
        elif fmt == "markdown":
            inc_rows = [line for line in out.splitlines() if line.startswith("| **Incubator** |")]
            assert inc_rows == [
                "| **Incubator** | configured (`https://incubator.example.com:8443`, "
                "auto_sync=`true`, api_key=`set`, db=`set`) |"
            ]
        else:
            parsed = json.loads(out)
            assert parsed["incubator_url_host"] == "https://incubator.example.com:8443"

    assert run_cli(["setup", "summarize", "--format", "json"], cwd=repo, global_env=global_env) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["incubator_configured"] is True
    assert payload["incubator_url_host"] == "https://incubator.example.com:8443"
    assert payload["incubator_auto_sync"] is True
    assert payload["api_key_configured"] is True
    assert payload["database_url_configured"] is True


def test_setup_summarize_output_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo, global_env = _init_repo_with_wizard(tmp_path)
    capsys.readouterr()

    out_rel = "reports/onboarding/setup.md"
    rc = run_cli(
        ["setup", "summarize", "--format", "markdown", "-o", out_rel],
        cwd=repo,
        global_env=global_env,
    )
    assert rc == 0
    stdout = capsys.readouterr().out
    assert out_rel in stdout

    written = (repo / out_rel).read_text(encoding="utf-8")
    assert "# SpecHatch Setup Summary — `acme-core`" in written


def test_setup_summarize_uninitialized_repo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "raw-app"\n', encoding="utf-8")
    global_env = tmp_path / "global.env"

    assert (
        run_cli(["setup", "summarize", "--format", "json"], cwd=tmp_path, global_env=global_env)
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["initialized"] is False
    assert payload["git_hook_installed"] is False
    assert "Python" in payload["detected_languages"]

    assert (
        run_cli(["setup", "summarize", "--format", "text"], cwd=tmp_path, global_env=global_env)
        == 0
    )
    text_out = capsys.readouterr().out
    assert "NOT INITIALIZED" in text_out
    assert "spechatch setup wizard" in text_out


def test_setup_summarize_mcp_profile_core(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, global_env = _init_repo_with_wizard(tmp_path)
    capsys.readouterr()

    rc = run_cli(
        ["setup", "summarize", "--format", "json", "--profile", "core"],
        cwd=repo,
        global_env=global_env,
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mcp_profile"] == "core"
    assert '"--profile"' in payload["mcp_snippet"]
    assert '"core"' in payload["mcp_snippet"]

    assert (
        sanitize_url_host("https://user:pw@example.com:8787/v1?x=1") == "https://example.com:8787"
    )
    assert sanitize_url_host("") is None


def test_setup_summarize_brownfield_hatch_hint_when_zero_specs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, global_env = _init_repo_with_wizard(tmp_path)
    src = repo / "src" / "acme"
    src.mkdir(parents=True)
    (src / "billing.py").write_text(
        "@router.get('/billing')\ndef get_billing():\n    return {}\n",
        encoding="utf-8",
    )
    capsys.readouterr()

    assert run_cli(["setup", "summarize", "--format", "json"], cwd=repo, global_env=global_env) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["specs_total"] == 0
    assert payload["brownfield_candidates_count"] == 1

    assert run_cli(["setup", "summarize", "--format", "text"], cwd=repo, global_env=global_env) == 0
    assert "spechatch hatch --dry-run" in capsys.readouterr().out

    assert (
        run_cli(["setup", "summarize", "--format", "markdown"], cwd=repo, global_env=global_env)
        == 0
    )
    assert "spechatch hatch --dry-run" in capsys.readouterr().out
