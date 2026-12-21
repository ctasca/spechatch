"""Tests for external spec linking, 13-provider parser, tracker config, CLI, and security (Spec 000115)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.agents import AVAILABLE_SKILLS, SKILL_CATALOG, render_skill
from spechatch.cli import run_cli
from spechatch.config import AgentsConfig, ProjectConfig, TrackerConfig, load_project_config
from spechatch.links import LinkError, find_unsafe_link_issues, parse_external_link
from spechatch.security_audit import run_security_audit
from spechatch.verify import verify_repository


@pytest.mark.parametrize(
    ("url", "expected_provider", "expected_kind", "expected_ref"),
    [
        ("https://acme.atlassian.net/browse/PROJ-123", "jira", "issue", "PROJ-123"),
        ("https://github.com/acme/app/issues/42", "github", "issue", "#42"),
        ("https://github.com/acme/app/pull/99", "github", "pr", "#99"),
        ("https://github.com/orgs/acme/projects/3/views/1", "github", "project", "project#3"),
        ("https://github.com/users/ctasca/projects/2", "github", "project", "project#2"),
        ("https://github.com/ctasca/spechatch/projects/1", "github", "project", "project#1"),
        ("https://gitlab.com/acme/app/-/issues/15", "gitlab", "issue", "#15"),
        ("https://gitlab.com/acme/app/-/merge_requests/17", "gitlab", "mr", "!17"),
        ("https://linear.app/acme/issue/ENG-88/oauth", "linear", "issue", "ENG-88"),
        ("https://dev.azure.com/acme/proj/_workitems/edit/321", "azure-devops", "issue", "AB#321"),
        ("https://dev.azure.com/acme/proj/_git/app/pullrequest/45", "azure-devops", "pr", "PR#45"),
        ("https://app.shortcut.com/acme/story/777/login", "shortcut", "issue", "sc-777"),
        ("https://bitbucket.org/acme/app/issues/12", "bitbucket", "issue", "#12"),
        ("https://bitbucket.org/acme/app/pull-requests/14", "bitbucket", "pr", "#14"),
        ("https://acme.youtrack.cloud/issue/YT-55", "youtrack", "issue", "YT-55"),
        (
            "https://acme.atlassian.net/wiki/spaces/ENG/pages/12345/Design",
            "confluence",
            "doc",
            "page-12345",
        ),
        (
            "https://www.notion.so/acme/Architecture-Spec-abc123",
            "notion",
            "doc",
            "Architecture-Spec-abc123",
        ),
        ("https://www.figma.com/design/abcXYZ123/Checkout-UI", "figma", "design", "abcXYZ123"),
        ("https://acme.sentry.io/issues/987654/", "sentry", "incident", "SENTRY-987654"),
        ("https://acme.pagerduty.com/incidents/P123ABC", "pagerduty", "incident", "P123ABC"),
        ("https://internal.example.com/rfcs/rfc-007", "custom", "custom", "rfc-007"),
    ],
)
def test_parse_all_13_providers_github_projects_and_custom(
    url: str,
    expected_provider: str,
    expected_kind: str,
    expected_ref: str,
) -> None:
    link = parse_external_link(url)
    assert link.provider == expected_provider
    assert link.kind == expected_kind
    assert link.ref == expected_ref
    assert link.url == url


def test_tracker_config_cli_shorthand_multi_spec_and_reverse_lookup(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert run_cli(["init", "--project", "acme"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "OAuth Login", "--local"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Session Refresh", "--local"], cwd=tmp_path) == 0

    # Configure tracker shorthand via `spechatch config set`
    assert (
        run_cli(
            [
                "config",
                "set",
                "trackers.jira.base_url",
                "https://acme.atlassian.net/browse/{ref}",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    assert run_cli(["config", "get", "trackers.jira.base_url"], cwd=tmp_path) == 0
    assert capsys.readouterr().out.strip() == "https://acme.atlassian.net/browse/{ref}"
    assert run_cli(["config", "validate"], cwd=tmp_path) == 0
    capsys.readouterr()

    # Link TWO specs in one command using Jira shorthand + relation + title
    assert (
        run_cli(
            [
                "link",
                "add",
                "000001",
                "000002",
                "PROJ-123",
                "--relation",
                "implements",
                "--title",
                "OAuth epic ticket",
                "--json",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    add_res = json.loads(capsys.readouterr().out)
    assert len(add_res["results"]) == 2
    assert all(r["changed"] is True for r in add_res["results"])
    assert add_res["results"][0]["link"]["url"] == "https://acme.atlassian.net/browse/PROJ-123"
    assert add_res["results"][0]["link"]["provider"] == "jira"

    # Idempotent re-add reports changed=False
    assert run_cli(["link", "add", "000001", "PROJ-123", "--json"], cwd=tmp_path) == 0
    re_add = json.loads(capsys.readouterr().out)
    assert re_add["results"][0]["changed"] is False

    # Reverse lookup by --ref PROJ-123 finds both specs
    assert run_cli(["link", "list", "--ref", "PROJ-123", "--json"], cwd=tmp_path) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["count"] == 2
    assert {item["spec_id"] for item in listed["links"]} == {"000001", "000002"}

    # Remove link from 000001
    assert run_cli(["link", "remove", "000001", "PROJ-123", "--json"], cwd=tmp_path) == 0
    rm_res = json.loads(capsys.readouterr().out)
    assert len(rm_res["results"][0]["removed"]) == 1

    # Reverse lookup now returns only 000002
    assert run_cli(["link", "list", "--ref", "PROJ-123", "--json"], cwd=tmp_path) == 0
    listed_after = json.loads(capsys.readouterr().out)
    assert listed_after["count"] == 1
    assert listed_after["links"][0]["spec_id"] == "000002"


def test_new_spec_with_repeatable_link_flag(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert run_cli(["init", "--project", "acme"], cwd=tmp_path) == 0
    assert (
        run_cli(
            [
                "new",
                "spec",
                "Billing Webhooks",
                "--local",
                "--link",
                "https://github.com/acme/app/issues/42",
                "--link",
                "https://github.com/orgs/acme/projects/5",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    assert run_cli(["link", "list", "000001", "--json"], cwd=tmp_path) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 2
    kinds = {item["kind"] for item in payload["links"]}
    assert kinds == {"issue", "project"}


def test_unsafe_links_flagged_by_parser_verify_and_security_audit(tmp_path: Path) -> None:
    with pytest.raises(LinkError):
        parse_external_link("javascript:alert(1)")
    with pytest.raises(LinkError):
        parse_external_link("https://acme.atlassian.net/browse/PROJ-1?token=supersecret")
    with pytest.raises(LinkError):
        parse_external_link("https://user:pass@acme.atlassian.net/browse/PROJ-1")

    assert (
        find_unsafe_link_issues("https://github.com/orgs/acme/projects/3?pane=issue&itemId=99")
        == []
    )
    assert find_unsafe_link_issues("https://acme.com/x?api_key=abc123")

    # Manually inject a tokenized link into a spec and verify both `verify` and `security audit` flag it
    assert run_cli(["init", "--project", "acme"], cwd=tmp_path) == 0
    (tmp_path / "specs").mkdir(exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    spec_dir = tmp_path / "specs" / "000001-unsafe"
    spec_dir.mkdir(parents=True, exist_ok=True)
    (spec_dir / "specification.md").write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Unsafe Link\n"
        "status: draft\n"
        "links:\n"
        "  - provider: custom\n"
        "    kind: custom\n"
        "    ref: leaked\n"
        "    url: https://example.com/item?token=secret_value_123\n"
        "    relation: tracks\n"
        "---\n\n# 000001 — Unsafe Link\n",
        encoding="utf-8",
    )
    (spec_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    assert run_cli(["roadmap", "sync", "--local"], cwd=tmp_path) == 0

    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    v_rep = verify_repository(cfg, tmp_path)
    assert v_rep.passed is False
    assert any(f.code == "unsafe_external_link" for f in v_rep.findings)

    sec_rep = run_security_audit(cfg, tmp_path, categories=["workspace"])
    assert sec_rep.passed is False
    assert any(f.code == "unsafe_external_link" for f in sec_rep.findings)


def test_spechatch_link_spec_core_skill_localized_in_all_5_locales() -> None:
    entry = next((e for e in SKILL_CATALOG if e.name == "spechatch-link-spec"), None)
    assert entry is not None
    assert entry.tier == "core"
    assert "spechatch-link-spec" in AVAILABLE_SKILLS
    assert "spechatch-link-spec" in AgentsConfig().skills

    cfg = ProjectConfig(project="demo")
    for loc in ("en-US", "es-ES", "it-IT", "fr-FR", "de-DE"):
        rendered = render_skill("spechatch-link-spec", cfg, locale=loc)
        assert "name: spechatch-link-spec" in rendered
        assert "spechatch link" in rendered
        assert "Incubator" in rendered


def test_tracker_config_rejects_missing_ref_placeholder() -> None:
    with pytest.raises(ValueError, match=r"\{ref\}"):
        TrackerConfig(base_url="https://acme.atlassian.net/browse/")
