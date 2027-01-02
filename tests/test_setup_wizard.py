from __future__ import annotations

import io
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.wizard import (
    StdlibAnsiPrompter,
    render_mcp_snippet,
    run_setup_wizard,
)


def _init_sample_git_repo(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo-service"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (tmp_path / "Makefile").write_text("test:\n\tpytest\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


class _ScriptedPrompter:
    """Deterministic test implementation of WizardPrompter."""

    def __init__(
        self,
        *,
        texts: list[str] | None = None,
        secrets: list[str] | None = None,
        confirms: list[bool] | None = None,
        selects: list[str] | None = None,
        multi_selects: list[list[str]] | None = None,
    ) -> None:
        self._texts = list(texts or [])
        self._secrets = list(secrets or [])
        self._confirms = list(confirms or [])
        self._selects = list(selects or [])
        self._multi_selects = list(multi_selects or [])

    def text(self, prompt: str, *, default: str = "") -> str:
        return self._texts.pop(0) if self._texts else default

    def secret(self, prompt: str, *, default: str = "") -> str:
        return self._secrets.pop(0) if self._secrets else default

    def confirm(self, prompt: str, *, default: bool = False) -> bool:
        return self._confirms.pop(0) if self._confirms else default

    def select(
        self,
        prompt: str,
        options: Sequence[tuple[str, str]],
        *,
        default: str | None = None,
    ) -> str:
        if self._selects:
            return self._selects.pop(0)
        return default if default is not None else options[0][0]

    def multi_select(
        self,
        prompt: str,
        options: Sequence[tuple[str, str]],
        *,
        defaults: Sequence[str] = (),
    ) -> list[str]:
        if self._multi_selects:
            return self._multi_selects.pop(0)
        return list(defaults)


def test_setup_wizard_yes_scaffolds_repo_and_passes_doctor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _init_sample_git_repo(tmp_path)
    global_env = tmp_path / "global.env"

    rc = run_cli(["setup", "--yes"], cwd=repo, global_env=global_env)
    assert rc == 0
    out = capsys.readouterr().out
    assert "SpecHatch Setup Wizard" in out
    assert '"spechatch"' in out
    assert "Doctor (local): PASSED" in out

    assert (repo / "spechatch.project.yml").is_file()
    assert (repo / "specs" / "constitution.md").is_file()
    assert (repo / ".agents" / "skills" / "spechatch-context" / "SKILL.md").is_file()
    # HF-0017 (AC-1): Git pre-commit hook prompt defaults to No under --yes
    assert not (repo / ".git" / "hooks" / "pre-commit").exists()

    # HF-0017 (AC-2): Explicitly opting in installs .git/hooks/pre-commit
    opt_in_dir = tmp_path / "opt_in"
    opt_in_dir.mkdir()
    opt_in_repo = _init_sample_git_repo(opt_in_dir)
    prompter = _ScriptedPrompter(
        texts=["optin"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            True,  # install git hooks (explicit opt-in)
            False,  # configure incubator
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], []],
    )
    summary = run_setup_wizard(opt_in_repo, prompter=prompter, global_env=global_env)
    assert any(a.action == "install_git_hooks" and a.applied for a in summary.actions)
    assert (opt_in_repo / ".git" / "hooks" / "pre-commit").is_file()


def test_setup_wizard_dry_run_writes_zero_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _init_sample_git_repo(tmp_path)
    before = sorted(
        p.relative_to(repo).as_posix() for p in repo.rglob("*") if ".git" not in p.parts
    )

    rc = run_cli(["setup", "wizard", "--dry-run", "--yes"], cwd=repo)
    assert rc == 0
    out = capsys.readouterr().out
    assert "[DRY RUN]" in out
    assert "no files were created or modified" in out

    after = sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*") if ".git" not in p.parts)
    assert after == before
    assert not (repo / "spechatch.project.yml").exists()
    assert not (repo / "specs").exists()
    assert not (repo / ".git" / "hooks" / "pre-commit").exists()


def test_setup_wizard_incubator_secrets_stored_and_redacted(tmp_path: Path) -> None:
    repo = _init_sample_git_repo(tmp_path)
    db_secret = "postgresql://user:super-secret-pass@db.example.com/spechatch"
    api_secret = "shk_test_secret_token_1234567890"
    prompter = _ScriptedPrompter(
        texts=["demo-service", "https://incubator.example.com"],
        secrets=[db_secret, api_secret],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # install git hooks
            False,  # enable live_spec_drift
            False,  # enable verify.coverage
            True,  # configure incubator
            True,  # enable auto_sync
        ],
        selects=["en-US", "strict", "core"],
        multi_selects=[["antigravity", "cursor"], []],
    )
    buf = io.StringIO()

    result = run_setup_wizard(
        repo,
        prompter=prompter,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "global.env",
        output=buf,
    )
    rendered = buf.getvalue()
    assert "--profile" in result.mcp_snippet
    assert "core" in result.mcp_snippet

    # Secrets must never appear in stdout summary or spechatch.project.yml
    assert db_secret not in rendered
    assert api_secret not in rendered
    assert "(set, hidden)" in rendered

    cfg_text = (repo / "spechatch.project.yml").read_text(encoding="utf-8")
    assert db_secret not in cfg_text
    assert api_secret not in cfg_text

    # Secrets must be persisted in .spechatch/.env
    env_file = repo / ".spechatch" / ".env"
    assert env_file.is_file()
    env_text = env_file.read_text(encoding="utf-8")
    assert "SPECHATCH_URL=https://incubator.example.com" in env_text
    assert db_secret in env_text
    assert api_secret in env_text
    assert "SPECHATCH_INCUBATOR_AUTO_SYNC=true" in env_text


def test_setup_wizard_non_tty_fails_fast(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _init_sample_git_repo(tmp_path)
    fake_stdin = io.StringIO("")
    monkeypatch.setattr("sys.stdin", fake_stdin)

    rc = run_cli(["setup", "wizard"], cwd=repo)
    assert rc == 1
    err = capsys.readouterr().err
    assert "requires an interactive terminal" in err
    assert "--yes" in err


def test_setup_wizard_idempotent_rerun(tmp_path: Path) -> None:
    repo = _init_sample_git_repo(tmp_path)
    global_env = tmp_path / "global.env"

    assert run_cli(["setup", "wizard", "--yes"], cwd=repo, global_env=global_env) == 0
    first_cfg = (repo / "spechatch.project.yml").read_text(encoding="utf-8")
    first_const = (repo / "specs" / "constitution.md").read_text(encoding="utf-8")

    # Re-run must preserve existing config & constitution without error
    assert run_cli(["setup", "wizard", "--yes"], cwd=repo, global_env=global_env) == 0
    assert (repo / "spechatch.project.yml").read_text(encoding="utf-8") == first_cfg
    assert (repo / "specs" / "constitution.md").read_text(encoding="utf-8") == first_const


def test_setup_wizard_compiler_and_brownfield_import(tmp_path: Path) -> None:
    repo = _init_sample_git_repo(tmp_path)
    (repo / "CLAUDE.md").write_text("# Team Rules\nAlways write typed Python.\n", encoding="utf-8")

    prompter = _ScriptedPrompter(
        texts=["demo-service"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            True,  # enable compiler
            False,  # gitignore_targets
            True,  # import brownfield IDE files
            False,  # install git hooks
            False,  # configure incubator
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["cursor", "claude"], []],
    )
    buf = io.StringIO()
    result = run_setup_wizard(
        repo,
        prompter=prompter,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "global.env",
        output=buf,
    )
    assert any(a.action == "import_brownfield" and a.applied for a in result.actions)
    assert (repo / ".spechatch" / "agents" / "rules").is_dir()


def test_setup_wizard_incubator_superuser_bootstrap_idempotent(tmp_path: Path) -> None:
    pytest.importorskip("sqlmodel")
    pytest.importorskip("argon2")

    repo = _init_sample_git_repo(tmp_path)
    sqlite_url = f"sqlite:///{(tmp_path / 'wizard_inc.db').as_posix()}"

    # First run creates superuser and saves generated shk_* API_KEY
    first_prompter = _ScriptedPrompter(
        texts=["demo-service", "http://127.0.0.1:8787", "admin"],
        secrets=[sqlite_url, "", "SuperSecretPass123!", "SuperSecretPass123!"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # install git hooks
            False,  # enable live_spec_drift
            False,  # enable verify.coverage
            True,  # configure incubator
            False,  # auto_sync
            True,  # create superuser
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], []],
    )
    first = run_setup_wizard(
        repo,
        prompter=first_prompter,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "global.env",
        output=io.StringIO(),
    )
    assert any(a.action == "admin_init" and a.applied for a in first.actions)
    env_text = (repo / ".spechatch" / ".env").read_text(encoding="utf-8")
    assert "SPECHATCH_API_KEY=shk_" in env_text

    # Second run against the same DB skips superuser creation idempotently
    second_prompter = _ScriptedPrompter(
        texts=["http://127.0.0.1:8787", "admin"],
        secrets=[sqlite_url, "", "SuperSecretPass123!", "SuperSecretPass123!"],
        confirms=[
            True,  # keep existing config
            False,  # overwrite constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # install git hooks
            False,  # enable live_spec_drift
            False,  # enable verify.coverage
            True,  # configure incubator
            False,  # auto_sync
            True,  # create superuser -> exists, skipped cleanly
        ],
        selects=["full"],
        multi_selects=[["antigravity"], []],
    )
    second = run_setup_wizard(
        repo,
        prompter=second_prompter,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "global.env",
        output=io.StringIO(),
    )
    assert any(a.action == "admin_init" and not a.applied for a in second.actions)


def test_stdlib_prompter_select_multiselect_and_validation() -> None:
    scripted = "\n".join(
        [
            "",  # text default
            "maybe",  # invalid confirm -> retry
            "y",  # valid confirm
            "99",  # invalid select -> retry
            "2",  # valid select
            "bad",  # invalid multi_select -> retry
            "1,3",  # valid multi_select
            "all",  # multi_select all
            "none",  # multi_select none
        ]
    )
    out = io.StringIO()
    p = StdlibAnsiPrompter(
        input_stream=io.StringIO(scripted + "\n"), output_stream=out, use_color=False
    )

    assert p.text("Name", default="acme") == "acme"
    assert p.confirm("Proceed?", default=False) is True
    assert p.select("Mode", [("a", "Alpha"), ("b", "Beta")], default="a") == "b"
    opts = [("one", "One"), ("two", "Two"), ("three", "Three")]
    assert p.multi_select("Pick", opts, defaults=["two"]) == ["one", "three"]
    assert p.multi_select("Pick all", opts) == ["one", "two", "three"]
    assert p.multi_select("Pick none", opts, defaults=["one"]) == []

    assert '"command": "spechatch"' in render_mcp_snippet("full")
    assert '"core"' in render_mcp_snippet("core")


def test_setup_wizard_scaffolds_blueprint_and_respects_dry_run_and_overwrite(
    tmp_path: Path,
) -> None:
    repo = _init_sample_git_repo(tmp_path)
    global_env = tmp_path / "global.env"

    # AC-2: --dry-run records planned create_blueprint without writing to disk
    dry_prompter = _ScriptedPrompter(
        texts=["demo-service", "Core Architecture", "docs/core-architecture-blueprint.md"],
        confirms=[
            True,  # generate constitution
            True,  # scaffold blueprint
            False,  # enable compiler
            False,  # install git hooks
            False,  # configure incubator
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], []],
    )
    dry_res = run_setup_wizard(
        repo,
        prompter=dry_prompter,
        dry_run=True,
        yes=False,
        global_env=global_env,
        output=io.StringIO(),
    )
    assert any(
        a.action == "create_blueprint"
        and not a.applied
        and a.detail == "docs/core-architecture-blueprint.md"
        for a in dry_res.actions
    )
    assert not (repo / "docs" / "core-architecture-blueprint.md").exists()

    # AC-1: Real run writes blueprint at custom path honoring locale
    real_prompter = _ScriptedPrompter(
        texts=["demo-service", "Core Architecture", "docs/core-architecture-blueprint.md"],
        confirms=[
            True,  # generate constitution
            True,  # scaffold blueprint
            False,  # enable compiler
            False,  # install git hooks
            False,  # configure incubator
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], []],
    )
    real_res = run_setup_wizard(
        repo,
        prompter=real_prompter,
        dry_run=False,
        yes=False,
        global_env=global_env,
        output=io.StringIO(),
    )
    bp_file = repo / "docs" / "core-architecture-blueprint.md"
    assert bp_file.is_file()
    assert "Core Architecture" in bp_file.read_text(encoding="utf-8")
    assert any(a.action == "create_blueprint" and a.applied for a in real_res.actions)

    # AC-3: Existing blueprint preserved untouched when user declines overwrite
    bp_file.write_text("# Custom Architecture Notes\n", encoding="utf-8")
    keep_prompter = _ScriptedPrompter(
        texts=["Core Architecture", "docs/core-architecture-blueprint.md"],
        confirms=[
            True,  # keep existing config
            False,  # overwrite constitution
            True,  # scaffold blueprint
            False,  # overwrite existing blueprint -> decline
            False,  # enable compiler
            False,  # install git hooks
            False,  # configure incubator
        ],
        selects=["full"],
        multi_selects=[["antigravity"], []],
    )
    keep_res = run_setup_wizard(
        repo,
        prompter=keep_prompter,
        dry_run=False,
        yes=False,
        global_env=global_env,
        output=io.StringIO(),
    )
    assert bp_file.read_text(encoding="utf-8") == "# Custom Architecture Notes\n"
    assert not any(a.action == "create_blueprint" for a in keep_res.actions)


def test_setup_wizard_brownfield_hatch_tip_and_interactive_confirm(tmp_path: Path) -> None:
    repo = _init_sample_git_repo(tmp_path)
    src = repo / "src" / "demo"
    src.mkdir(parents=True)
    (src / "orders.py").write_text(
        "@router.post('/orders')\ndef create_order():\n    return {}\n",
        encoding="utf-8",
    )
    global_env = tmp_path / "global.env"

    # AC-2: --yes detects brownfield candidates, does NOT auto-hatch, and prints tip
    from spechatch.wizard import DefaultsPrompter

    out_yes = io.StringIO()
    res_yes = run_setup_wizard(
        repo,
        prompter=DefaultsPrompter(),
        yes=True,
        dry_run=False,
        global_env=global_env,
        output=out_yes,
    )
    assert res_yes.brownfield_candidates_found == 1
    assert res_yes.hatched_specs_count == 0
    assert "spechatch hatch --dry-run" in out_yes.getvalue()

    # AC-1: Interactive confirmation hatches starter draft spec
    prompter = _ScriptedPrompter(
        confirms=[
            True,  # keep existing config
            False,  # overwrite constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # install git hooks
            False,  # enable live_spec_drift
            False,  # enable verify.coverage
            False,  # configure incubator
            True,  # hatch brownfield starter specs
        ],
        selects=["full"],
        multi_selects=[["antigravity"], []],
    )
    res_int = run_setup_wizard(
        repo,
        prompter=prompter,
        yes=False,
        dry_run=False,
        global_env=global_env,
        output=io.StringIO(),
    )
    assert res_int.brownfield_candidates_found == 1
    assert res_int.hatched_specs_count == 1
    assert any(a.action == "hatch_brownfield" and a.applied for a in res_int.actions)
    assert len(list((repo / "specs").glob("0000*"))) == 1


def test_wizard_warns_when_incubator_already_running_before_superuser_init(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BUG-0015 AC-5: warn user to reuse existing Incubator & API key instead of second SQLite DB."""
    from spechatch import wizard as wizard_mod

    repo = _init_sample_git_repo(tmp_path)
    monkeypatch.setattr(wizard_mod, "_incubator_extra_installed", lambda: True)
    monkeypatch.setattr(wizard_mod, "_incubator_already_reachable", lambda _url: True)

    out = io.StringIO()
    prompter = _ScriptedPrompter(
        texts=["routescope", "http://127.0.0.1:8787"],
        secrets=["", ""],  # blank DATABASE_URL, blank API_KEY
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # install git hooks
            False,  # enable live_spec_drift
            False,  # enable verify.coverage
            True,  # configure incubator
            False,  # auto_sync
            False,  # decline superuser init after seeing warning
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], []],
    )
    run_setup_wizard(
        repo,
        prompter=prompter,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "global.env",
        output=out,
    )
    rendered = out.getvalue()
    assert "already running at http://127.0.0.1:8787" in rendered
    assert "reuse your existing API key" in rendered
    assert "second local SQLite database" in rendered


def test_setup_wizard_optional_sandbox_policy_compile_and_dry_run(tmp_path: Path) -> None:
    """000099 (AC-4): Setup wizard optionally enables and compiles IDE sandbox configs."""
    from spechatch.config import load_project_config

    # 1. Dry-run with sandbox enabled writes no files
    dry_repo = tmp_path / "sbdry"
    dry_repo.mkdir()
    dry_prompter = _ScriptedPrompter(
        texts=["sbdry"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # enable live_spec_drift
            False,  # enable verify.coverage
            False,  # configure incubator
            True,  # configure sandbox
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], [], ["claude-code", "jetbrains"]],
    )
    dry_res = run_setup_wizard(
        dry_repo,
        prompter=dry_prompter,
        dry_run=True,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    sb_dry_actions = [a for a in dry_res.actions if a.action == "compile_sandbox"]
    assert len(sb_dry_actions) == 1
    assert sb_dry_actions[0].applied is False
    assert not (dry_repo / ".claude" / "settings.json").exists()
    assert not (dry_repo / ".aiignore").exists()

    # 2. Real run enables sandbox in spechatch.project.yml and compiles selected targets
    repo = tmp_path / "sbreal"
    repo.mkdir()
    prompter = _ScriptedPrompter(
        texts=["sbreal"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # enable live_spec_drift
            False,  # enable verify.coverage
            False,  # configure incubator
            True,  # configure sandbox
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], [], ["claude-code", "jetbrains"]],
    )
    res = run_setup_wizard(
        repo,
        prompter=prompter,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    sb_actions = [a for a in res.actions if a.action == "compile_sandbox"]
    assert len(sb_actions) == 1
    assert sb_actions[0].applied is True
    assert (repo / ".claude" / "settings.json").is_file()
    assert (repo / ".aiignore").is_file()
    cfg = load_project_config(repo / "spechatch.project.yml")
    assert cfg.sandbox.enabled is True
    assert cfg.sandbox.targets == ["claude-code", "jetbrains"]


def test_setup_wizard_makefile_append_overwrite_skip_and_dry_run(tmp_path: Path) -> None:
    """000103 (AC-3, AC-4, AC-5): Setup wizard supports creating and appending Makefile/justfile."""
    from spechatch.makefile_gen import MANAGED_BEGIN, MANAGED_END

    # 1. Existing Makefile + dry-run + append leaves file untouched
    dry_repo = tmp_path / "mkdry"
    dry_repo.mkdir()
    orig_mk = ".PHONY: custom\ncustom:\n\t@echo custom\n"
    (dry_repo / "Makefile").write_text(orig_mk, encoding="utf-8")

    dry_prompter = _ScriptedPrompter(
        texts=["mkdry"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # enable live_spec_drift
            False,  # enable verify.coverage
            False,  # configure incubator
            False,  # configure sandbox
            True,  # generate/append shortcuts
        ],
        selects=["en-US", "strict", "full", "makefile", "append"],
        multi_selects=[["antigravity"], []],
    )
    dry_res = run_setup_wizard(
        dry_repo,
        prompter=dry_prompter,
        dry_run=True,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    mk_dry_actions = [a for a in dry_res.actions if a.action == "create_makefile"]
    assert len(mk_dry_actions) == 1
    assert mk_dry_actions[0].applied is False
    assert "append" in mk_dry_actions[0].detail.lower()
    assert (dry_repo / "Makefile").read_text(encoding="utf-8") == orig_mk

    # 2. Existing Makefile + real append preserves custom targets and adds managed block
    repo = tmp_path / "mkappend"
    repo.mkdir()
    (repo / "Makefile").write_text(orig_mk, encoding="utf-8")
    prompter_append = _ScriptedPrompter(
        texts=["mkappend"],
        confirms=[True, False, False, False, False, False, False, True],
        selects=["en-US", "strict", "full", "both", "append"],
        multi_selects=[["antigravity"], []],
    )
    res_append = run_setup_wizard(
        repo,
        prompter=prompter_append,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    mk_actions = [a for a in res_append.actions if a.action == "create_makefile"]
    jf_actions = [a for a in res_append.actions if a.action == "create_justfile"]
    assert len(mk_actions) == 1 and mk_actions[0].applied is True
    assert "appended" in mk_actions[0].detail
    assert len(jf_actions) == 1 and jf_actions[0].applied is True
    assert "created" in jf_actions[0].detail

    mk_text = (repo / "Makefile").read_text(encoding="utf-8")
    assert "custom:\n\t@echo custom" in mk_text
    assert MANAGED_BEGIN in mk_text and MANAGED_END in mk_text
    assert "sh-sandbox:" in mk_text
    assert (repo / "justfile").is_file()

    # 3. Existing Makefile + skip leaves file untouched
    skip_repo = tmp_path / "mkskip"
    skip_repo.mkdir()
    (skip_repo / "Makefile").write_text(orig_mk, encoding="utf-8")
    prompter_skip = _ScriptedPrompter(
        texts=["mkskip"],
        confirms=[True, False, False, False, False, False, False, True],
        selects=["en-US", "strict", "full", "makefile", "skip"],
        multi_selects=[["antigravity"], []],
    )
    res_skip = run_setup_wizard(
        skip_repo,
        prompter=prompter_skip,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    assert any(a.action == "skip_makefile" for a in res_skip.actions)
    assert (skip_repo / "Makefile").read_text(encoding="utf-8") == orig_mk

    # 4. Existing Makefile + overwrite replaces entire file
    ov_repo = tmp_path / "mkoverwrite"
    ov_repo.mkdir()
    (ov_repo / "Makefile").write_text(orig_mk, encoding="utf-8")
    prompter_ov = _ScriptedPrompter(
        texts=["mkoverwrite"],
        confirms=[True, False, False, False, False, False, False, True],
        selects=["en-US", "strict", "full", "makefile", "overwrite"],
        multi_selects=[["antigravity"], []],
    )
    res_ov = run_setup_wizard(
        ov_repo,
        prompter=prompter_ov,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    ov_actions = [a for a in res_ov.actions if a.action == "create_makefile"]
    assert len(ov_actions) == 1 and "overwritten" in ov_actions[0].detail
    ov_text = (ov_repo / "Makefile").read_text(encoding="utf-8")
    assert "custom:" not in ov_text
    assert MANAGED_BEGIN in ov_text


def test_setup_wizard_makefile_malformed_markers_warns_without_crashing(tmp_path: Path) -> None:
    """000103 (AC-6): Malformed markers during wizard append emit a non-fatal warning."""
    from spechatch.makefile_gen import MANAGED_BEGIN

    repo = tmp_path / "mkbad"
    repo.mkdir()
    bad_mk = f"custom:\n\t@true\n{MANAGED_BEGIN}\n# missing end marker\n"
    (repo / "Makefile").write_text(bad_mk, encoding="utf-8")

    prompter = _ScriptedPrompter(
        texts=["mkbad"],
        confirms=[True, False, False, False, False, False, False, True],
        selects=["en-US", "strict", "full", "makefile", "append"],
        multi_selects=[["antigravity"], []],
    )
    out = io.StringIO()
    res = run_setup_wizard(
        repo,
        prompter=prompter,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=out,
    )
    warnings = [a for a in res.actions if a.action == "create_makefile_warning"]
    assert len(warnings) == 1
    assert warnings[0].applied is False
    assert "Malformed spechatch managed markers" in warnings[0].detail
    assert (repo / "Makefile").read_text(encoding="utf-8") == bad_mk


def test_setup_wizard_opt_in_live_spec_drift_prompt(tmp_path: Path) -> None:
    """000113 (AC-5): Setup wizard defaults verify.live_spec_drift to false and enables it on opt-in."""
    from spechatch.config import load_project_config

    # Default --yes keeps verify.live_spec_drift=false
    repo_default = tmp_path / "drift_default"
    repo_default.mkdir()
    run_setup_wizard(
        repo_default,
        prompter=_ScriptedPrompter(),
        yes=True,
        dry_run=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    assert (
        load_project_config(repo_default / "spechatch.project.yml").verify.live_spec_drift is False
    )

    # Interactive opt-in enables verify.live_spec_drift=true
    repo_opt_in = tmp_path / "drift_opt_in"
    repo_opt_in.mkdir()
    prompter = _ScriptedPrompter(
        texts=["drift-opt-in"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            True,  # enable live_spec_drift
            False,  # configure incubator
            False,  # configure sandbox
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], []],
    )
    res = run_setup_wizard(
        repo_opt_in,
        prompter=prompter,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    assert any(a.action == "configure_live_spec_drift" and a.applied for a in res.actions)
    assert load_project_config(repo_opt_in / "spechatch.project.yml").verify.live_spec_drift is True


def test_setup_wizard_ssot_optional_packs_include_non_default_core_packs() -> None:
    """000165 (AC-1, AC-2): wizard.py uses wizard_steps SSOT so non-default core packs are selectable."""
    from spechatch import wizard as wizard_mod
    from spechatch.wizard_steps import (
        wizard_default_skills,
        wizard_optional_pack_options,
        wizard_optional_rule_pack_names,
        wizard_optional_skill_names,
    )

    assert wizard_optional_pack_options() == wizard_mod._OPTIONAL_PACK_OPTIONS
    opt_skills = wizard_optional_skill_names()
    opt_rules = wizard_optional_rule_pack_names()
    default_skills = set(wizard_default_skills())

    # Zero default skills appear as optional; global-only setup wizard is excluded
    assert opt_skills.isdisjoint(default_skills)
    assert "spechatch-setup-wizard" not in opt_skills

    # Non-default core-tier packs are now selectable
    assert "spechatch-retro" in opt_skills
    assert "spechatch-incubator-ops" in opt_skills
    assert "gitflow" in opt_rules
    assert "quality-gate" in opt_rules
    assert "release" in opt_rules
    assert "typed-config" in opt_rules


def test_setup_wizard_opt_in_verify_coverage_and_ci_init(tmp_path: Path) -> None:
    """000165 (AC-4): Setup wizard supports opt-in verify.coverage and GitHub Actions ci init."""
    from spechatch.config import load_project_config

    # 1. --yes leaves both verify.coverage and CI workflow disabled by default
    repo_yes = tmp_path / "cov_yes"
    repo_yes.mkdir()
    run_setup_wizard(
        repo_yes,
        prompter=_ScriptedPrompter(),
        yes=True,
        dry_run=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    assert load_project_config(repo_yes / "spechatch.project.yml").verify.coverage == "off"
    assert not (repo_yes / ".github" / "workflows" / "spechatch-verify.yml").exists()

    # 2. Dry-run opting into verify.coverage and ci init writes zero files
    repo_dry = tmp_path / "cov_dry"
    repo_dry.mkdir()
    prompter_dry = _ScriptedPrompter(
        texts=["cov-dry"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # enable live_spec_drift
            True,  # enable verify.coverage
            False,  # configure incubator
            False,  # configure sandbox
            False,  # shortcuts
            True,  # scaffold CI workflow
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], []],
    )
    dry_res = run_setup_wizard(
        repo_dry,
        prompter=prompter_dry,
        dry_run=True,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    assert any(a.action == "configure_verify_coverage" and not a.applied for a in dry_res.actions)
    assert any(a.action == "create_ci_workflow" and not a.applied for a in dry_res.actions)
    assert not (repo_dry / ".github" / "workflows" / "spechatch-verify.yml").exists()

    # 3. Real opt-in persists verify.coverage=true and scaffolds .github/workflows/spechatch-verify.yml
    repo_real = tmp_path / "cov_real"
    repo_real.mkdir()
    prompter_real = _ScriptedPrompter(
        texts=["cov-real"],
        confirms=[
            True,  # generate constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # enable live_spec_drift
            True,  # enable verify.coverage
            False,  # configure incubator
            False,  # configure sandbox
            False,  # shortcuts
            True,  # scaffold CI workflow
        ],
        selects=["en-US", "strict", "full"],
        multi_selects=[["antigravity"], []],
    )
    res_real = run_setup_wizard(
        repo_real,
        prompter=prompter_real,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    assert any(a.action == "configure_verify_coverage" and a.applied for a in res_real.actions)
    assert any(a.action == "create_ci_workflow" and a.applied for a in res_real.actions)
    assert load_project_config(repo_real / "spechatch.project.yml").verify.coverage == "warn"
    wf = repo_real / ".github" / "workflows" / "spechatch-verify.yml"
    assert wf.is_file()

    # 4. Existing workflow preserved when overwrite declined
    wf.write_text("# custom workflow\n", encoding="utf-8")
    prompter_keep = _ScriptedPrompter(
        confirms=[
            True,  # keep existing config
            False,  # overwrite constitution
            False,  # scaffold blueprint
            False,  # enable compiler
            False,  # enable live_spec_drift
            True,  # keep verify.coverage=True
            False,  # configure incubator
            False,  # configure sandbox
            False,  # shortcuts
            True,  # scaffold CI workflow
            False,  # decline overwrite
        ],
        selects=["full"],
        multi_selects=[["antigravity"], []],
    )
    res_keep = run_setup_wizard(
        repo_real,
        prompter=prompter_keep,
        dry_run=False,
        yes=False,
        global_env=tmp_path / "empty.env",
        output=io.StringIO(),
    )
    assert any(a.action == "skip_ci_workflow" and not a.applied for a in res_keep.actions)
    assert wf.read_text(encoding="utf-8") == "# custom workflow\n"
