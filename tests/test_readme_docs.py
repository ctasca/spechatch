from __future__ import annotations

import argparse
import re
from pathlib import Path

from spechatch import config as cfg_mod
from spechatch.cli import INCUBATOR_COMMANDS, LOCAL_COMMANDS, build_parser
from spechatch.manpage import render_markdown_reference
from spechatch.settings import SpechatchSettings

REPO_ROOT = Path(__file__).resolve().parents[1]


def _extract_top_level_commands(parser: argparse.ArgumentParser) -> set[str]:
    commands: set[str] = set()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            commands.update(action.choices.keys())
    return commands


def test_cli_reference_documents_all_cli_commands() -> None:
    cli_ref = (REPO_ROOT / "docs/cli-reference.md").read_text(encoding="utf-8")
    commands = _extract_top_level_commands(build_parser())
    assert commands, "Expected registered CLI subcommands"

    missing = [
        cmd
        for cmd in sorted(commands)
        if f"`{cmd}`" not in cli_ref and f"spechatch {cmd}" not in cli_ref
    ]
    assert missing == [], f"CLI commands missing from docs/cli-reference.md: {missing}"


def test_config_docs_and_env_example_document_all_settings_vars() -> None:
    config_doc = (REPO_ROOT / "docs/project-config-reference.md").read_text(encoding="utf-8")
    env_example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")

    expected_vars = [f"SPECHATCH_{name.upper()}" for name in SpechatchSettings.model_fields]
    missing_doc = [v for v in expected_vars if v not in config_doc]
    missing_env = [v for v in expected_vars if v not in env_example]

    assert missing_doc == [], (
        f"Settings env vars missing from docs/project-config-reference.md: {missing_doc}"
    )
    assert missing_env == [], f"Settings env vars missing from .env.example: {missing_env}"


def test_readme_stays_concise_and_has_seo_keywords() -> None:
    """000112 (AC-1, AC-4): README.md stays concise (<=320 lines) and pyproject.toml has SEO keywords."""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert len(readme.splitlines()) <= 320, (
        f"README.md grew to {len(readme.splitlines())} lines (limit 320); keep deep references in docs/"
    )
    assert "https://spechatch.dev/guides/cli-reference/" in readme
    assert "(https://spechatch.dev/guides/)" not in readme

    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for kw in (
        "cursor",
        "claude-code",
        "codex",
        "windsurf",
        "adr",
        "sandbox",
        "bdd",
        "specifications",
    ):
        assert f'"{kw}"' in pyproject, f"Missing PyPI SEO keyword '{kw}' in pyproject.toml"

    inc_doc = (REPO_ROOT / "docs/incubator-setup.md").read_text(encoding="utf-8")
    assert "Incubator HTTP & SSE API Reference" in inc_doc
    assert "POST /projects/{slug}/roadmap/bulk" in inc_doc


def test_readme_version_badge_matches_pyproject() -> None:
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    ver_match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.MULTILINE)
    assert ver_match is not None
    expected_version = ver_match.group(1)

    badge = f"![Version](https://img.shields.io/badge/version-{expected_version}-6366f1)"
    assert badge in readme, f"Expected version badge '{badge}' in README.md"


def test_cli_help_commands_are_sorted_alphabetically() -> None:
    parser = build_parser()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            choice_keys = list(action.choices.keys())
            assert choice_keys == sorted(choice_keys)
            help_keys = [item.dest for item in action._choices_actions]
            assert help_keys == sorted(help_keys)
            for sub in action.choices.values():
                if isinstance(sub, argparse.ArgumentParser):
                    for sub_action in sub._actions:
                        if isinstance(sub_action, argparse._SubParsersAction):
                            sub_keys = list(sub_action.choices.keys())
                            assert sub_keys == sorted(sub_keys)


def test_docs_guides_and_images_integrity() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "spechatch-screenshots/" in gitignore

    expected_guides = (
        "docs/methodology-and-philosophy.md",
        "docs/getting-started.md",
        "docs/external-spec-linking.md",
        "docs/truth-driven-lifecycle-engineering.md",
        "docs/project-config-reference.md",
        "docs/ai-agents-and-mcp.md",
        "docs/universal-agent-compiler.md",
        "docs/incubator-setup.md",
        "docs/webhooks-and-notifications.md",
        "docs/cli-reference.md",
    )
    docs_dir = REPO_ROOT / "docs"
    image_links_checked = 0

    for rel_guide in expected_guides:
        guide_path = REPO_ROOT / rel_guide
        assert guide_path.is_file(), f"Missing documentation guide: {rel_guide}"
        assert f"https://github.com/ctasca/spechatch/blob/main/{rel_guide}" in readme, (
            f"README.md missing PyPI-safe GitHub link to {rel_guide}"
        )

        content = guide_path.read_text(encoding="utf-8")
        for img_rel in re.findall(r"!\[[^\]]*\]\((images/[^)]+)\)", content):
            img_path = docs_dir / img_rel
            assert img_path.is_file(), f"Broken image link '{img_rel}' in {rel_guide}"
            assert img_path.stat().st_size > 0, f"Empty image file: {img_path}"
            image_links_checked += 1

    assert image_links_checked >= 11, f"Expected >=11 screenshot links, found {image_links_checked}"

    cli_ref = (REPO_ROOT / "docs/cli-reference.md").read_text(encoding="utf-8")
    expected_cli_ref = render_markdown_reference(
        build_parser(),
        local_commands=LOCAL_COMMANDS,
        incubator_commands=INCUBATOR_COMMANDS,
    )
    assert cli_ref == expected_cli_ref, (
        "docs/cli-reference.md is out of sync; run 'spechatch man --markdown -o docs/cli-reference.md'"
    )


def test_project_config_reference_covers_all_schema_fields() -> None:
    doc = (REPO_ROOT / "docs/project-config-reference.md").read_text(encoding="utf-8")
    models = (
        cfg_mod.ProjectConfig,
        cfg_mod.PathsConfig,
        cfg_mod.CounterConfig,
        cfg_mod.TestsConfig,
        cfg_mod.TestRunnerConfig,
        cfg_mod.StatusesConfig,
        cfg_mod.StatusDefinition,
        cfg_mod.HooksConfig,
        cfg_mod.HookCommand,
        cfg_mod.AgentsConfig,
        cfg_mod.AgentCompilerConfig,
        cfg_mod.CommandsConfig,
        cfg_mod.CommandEntrypointConfig,
        cfg_mod.CommandTargetConfig,
        cfg_mod.SecurityConfig,
        cfg_mod.SecurityScannerConfig,
    )
    missing: list[str] = []
    for model in models:
        for name, field_info in model.model_fields.items():
            yaml_key = field_info.alias or name
            if yaml_key not in doc:
                missing.append(f"{model.__name__}.{yaml_key}")
    assert missing == [], f"Config fields missing from docs/project-config-reference.md: {missing}"

    for lang_keyword in ("pytest", "vitest", "React", "phpunit", "cargo nextest", "--runner"):
        assert lang_keyword in doc, f"Missing multi-language runner example '{lang_keyword}'"


def test_universal_agent_compiler_guide_covers_all_adapters_and_config_fields() -> None:
    from spechatch.agent_compiler import ADAPTER_REGISTRY

    doc = (REPO_ROOT / "docs/universal-agent-compiler.md").read_text(encoding="utf-8")
    missing_adapters = [t for t in sorted(ADAPTER_REGISTRY.keys()) if f"`{t}`" not in doc]
    assert missing_adapters == [], (
        f"Compiler targets missing from docs/universal-agent-compiler.md: {missing_adapters}"
    )

    missing_fields = [name for name in cfg_mod.AgentCompilerConfig.model_fields if name not in doc]
    assert missing_fields == [], (
        f"AgentCompilerConfig fields missing from docs/universal-agent-compiler.md: {missing_fields}"
    )


def test_step_by_step_guide_exists_and_covers_lifecycle() -> None:
    guide_path = REPO_ROOT / "docs/step-by-step-guide.md"
    assert guide_path.is_file(), "docs/step-by-step-guide.md must exist"
    guide = guide_path.read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/step-by-step-guide.md" in readme

    required_snippets = (
        "spechatch completion zsh --install",
        "spechatch completion bash --install",
        "spechatch completion powershell --install",
        "spechatch create blueprint",
        ".spechatch/templates/blueprint.md",
        "spechatch init --scan",
        "spechatch constitute --scan",
        "spechatch config set",
        "spechatch agents list",
        "spechatch agents sync",
        "spechatch mcp",
        "spechatch new spec",
        "spechatch clarify",
        "spechatch inspect",
        "spechatch step",
        "spechatch verify",
        "spechatch security audit",
        "spechatch test run",
        "spechatch version bump",
        "spechatch roadmap sync",
        "spechatch changelog",
        "spechatch serve --auth",
    )
    missing = [snippet for snippet in required_snippets if snippet not in guide]
    assert missing == [], (
        f"Key lifecycle snippets missing from docs/step-by-step-guide.md: {missing}"
    )


def test_cloud_deployment_guide_exists_and_covers_recipes() -> None:
    guide_path = REPO_ROOT / "docs/cloud-deployment-guide.md"
    assert guide_path.is_file(), "docs/cloud-deployment-guide.md must exist"
    guide = guide_path.read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/cloud-deployment-guide.md" in readme

    for img in (
        "docs/images/cloud-run-deploy-healthcheck.png",
        "docs/images/cloud-run-ping-json.png",
    ):
        assert (REPO_ROOT / img).is_file(), f"Missing cloud deployment screenshot: {img}"

    required_snippets = (
        "spechatch incubator init",
        "gcloud secrets create",
        "gcloud run deploy",
        "SPECHATCH_AUTH_ENABLED=true",
        "spechatch healthcheck",
        "spechatch ping --json",
        "Cloudflare Containers",
        "Fly.io",
        "Can't locate revision",
    )
    missing = [snippet for snippet in required_snippets if snippet not in guide]
    assert missing == [], (
        f"Key cloud deployment snippets missing from docs/cloud-deployment-guide.md: {missing}"
    )


def test_architectural_decisions_clip_assets_and_guide_link() -> None:
    guide_path = REPO_ROOT / "docs/architectural-decisions.md"
    assert guide_path.is_file(), "docs/architectural-decisions.md must exist"
    guide = guide_path.read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "https://github.com/ctasca/spechatch/blob/main/docs/architectural-decisions.md" in readme

    gif_link = "../media/clips/architectural-decisions/clip7-architectural-decisions.gif"
    assert gif_link in guide, (
        f"Missing clip7 GIF link in docs/architectural-decisions.md: {gif_link}"
    )

    clip_dir = REPO_ROOT / "media/clips/architectural-decisions"
    for filename in (
        "clip7-architectural-decisions.tape",
        "clip7-architectural-decisions.gif",
        "clip7-architectural-decisions.mp4",
    ):
        asset = clip_dir / filename
        assert asset.is_file(), f"Missing architectural decisions clip asset: {asset}"
        assert asset.stat().st_size > 0, f"Empty architectural decisions clip asset: {asset}"

    tape = (clip_dir / "clip7-architectural-decisions.tape").read_text(encoding="utf-8")
    for snippet in (
        'Output "media/clips/architectural-decisions/clip7-architectural-decisions.gif"',
        'Output "media/clips/architectural-decisions/clip7-architectural-decisions.mp4"',
        "spechatch decisions add",
        "spechatch decisions show",
        "spechatch verify --staged",
        "spechatch decisions supersede",
        "spechatch decisions list --status all",
        "spechatch roadmap sync",
        "spechatch status",
    ):
        assert snippet in tape, f"Expected snippet missing from clip7 tape: {snippet}"


def test_setup_wizard_clip_assets_and_guide_link() -> None:
    guide_path = REPO_ROOT / "docs/getting-started.md"
    assert guide_path.is_file(), "docs/getting-started.md must exist"
    guide = guide_path.read_text(encoding="utf-8")

    gif_link = "../media/clips/setup-wizard/clip8-setup-wizard.gif"
    assert gif_link in guide, f"Missing clip8 GIF link in docs/getting-started.md: {gif_link}"

    clip_dir = REPO_ROOT / "media/clips/setup-wizard"
    for filename in (
        "clip8-setup-wizard.tape",
        "clip8-setup-wizard.gif",
        "clip8-setup-wizard.mp4",
    ):
        asset = clip_dir / filename
        assert asset.is_file(), f"Missing setup wizard clip asset: {asset}"
        assert asset.stat().st_size > 0, f"Empty setup wizard clip asset: {asset}"

    tape = (clip_dir / "clip8-setup-wizard.tape").read_text(encoding="utf-8")
    for snippet in (
        'Output "media/clips/setup-wizard/clip8-setup-wizard.gif"',
        'Output "media/clips/setup-wizard/clip8-setup-wizard.mp4"',
        "spechatch setup",
        "spechatch setup summarize",
        "spechatch status",
    ):
        assert snippet in tape, f"Expected snippet missing from clip8 tape: {snippet}"


def test_narrative_docs_freshness_v096() -> None:
    """000105 (AC-1..AC-5): Narrative docs stay free of stale counts and cover v0.96 webhooks."""
    docs_dir = REPO_ROOT / "docs"
    stale_phrases = ("29-pack", "31 bundled packs", "15-tool")
    for md_file in sorted(docs_dir.glob("*.md")):
        if md_file.name == "cli-reference.md":
            continue
        text = md_file.read_text(encoding="utf-8")
        for phrase in stale_phrases:
            assert phrase not in text, f"Stale phrase '{phrase}' found in docs/{md_file.name}"

    webhooks_doc = (docs_dir / "webhooks-and-notifications.md").read_text(encoding="utf-8")
    for required in (
        "roadmap.summarized",
        "SPECHATCH_WEBHOOK_BATCH_THRESHOLD",
        "decision.created",
        "--webhook",
        "--webhook-url",
        "--since",
        "--mode grouped",
    ):
        assert required in webhooks_doc, (
            f"Missing '{required}' in docs/webhooks-and-notifications.md"
        )

    ai_doc = (docs_dir / "ai-agents-and-mcp.md").read_text(encoding="utf-8")
    for required in (
        "46 bundled packs",
        "spechatch-checkpoint",
        "spechatch-understand",
        "spechatch-roadmap-summarize",
        "spechatch-decisions",
        "spechatch-ask",
        "spechatch-link-spec",
        "spechatch-release",
        "spechatch-review",
        "spechatch-security",
        "spechatch-triage",
        "spechatch-onboard",
        "spechatch-hatch",
    ):
        assert required in ai_doc, f"Missing '{required}' in docs/ai-agents-and-mcp.md"

    gs_doc = (docs_dir / "getting-started.md").read_text(encoding="utf-8")
    for required in ("spechatch doctor --tokens", "spechatch understand", "spechatch ask"):
        assert required in gs_doc, f"Missing '{required}' in docs/getting-started.md"


def test_external_spec_linking_and_tdle_guides_full_coverage() -> None:
    """000118 (AC-1, AC-2, AC-3): Dedicated guides cover all providers, routes, lint codes, and attest."""
    docs_dir = REPO_ROOT / "docs"

    linking_doc = (docs_dir / "external-spec-linking.md").read_text(encoding="utf-8")
    for required in (
        "jira",
        "github",
        "gitlab",
        "linear",
        "azure-devops",
        "shortcut",
        "bitbucket",
        "youtrack",
        "confluence",
        "notion",
        "figma",
        "sentry",
        "pagerduty",
        "custom",
        "GitHub Projects",
        "implements",
        "tracks",
        "fixes",
        "blocks",
        "references",
        "spechatch link add",
        "spechatch link remove",
        "spechatch link list",
        "spechatch new",
        "--link",
        "/links/query",
        "spec.linked",
        "spec.unlinked",
        "{{provider}}",
        "{{ref}}",
        "{{url}}",
        "{{relation}}",
        "spechatch-link-spec",
    ):
        assert required in linking_doc, f"Missing '{required}' in docs/external-spec-linking.md"

    tdle_doc = (docs_dir / "truth-driven-lifecycle-engineering.md").read_text(encoding="utf-8")
    for required in (
        "Truth-Driven Lifecycle Engineering",
        "Python",
        "JavaScript / TypeScript",
        "Go",
        "Rust",
        "PHP",
        "fake_green_empty_test",
        "fake_green_trivial_assert",
        "fake_green_unconditional_skip",
        "fake_green_no_assertions",
        "fake_green_syntax_error",
        "spechatch: allow-fake-green",
        "allow-no-assert",
        "verify.lint_tests",
        "--lint-tests",
        "--staged",
        "--diff",
        "spechatch attest",
        "--verify",
        "bundle_sha256",
        "schema_version",
    ):
        assert required in tdle_doc, (
            f"Missing '{required}' in docs/truth-driven-lifecycle-engineering.md"
        )

    # Verify zero broken relative ./slug.md links in both new guides
    for guide_name in ("external-spec-linking.md", "truth-driven-lifecycle-engineering.md"):
        content = (docs_dir / guide_name).read_text(encoding="utf-8")
        for rel_target in re.findall(r"\]\(\./([a-z0-9-]+\.md)(?:#[^)]+)?\)", content):
            assert (docs_dir / rel_target).is_file(), (
                f"Broken relative link './{rel_target}' in docs/{guide_name}"
            )


def test_readme_contains_no_decorative_emojis() -> None:
    """HF-0021 (AC-1, AC-2): README.md uses clean typography with zero decorative Unicode emojis."""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    emoji_re = re.compile(
        "["
        "\U0001f300-\U0001faff"  # Misc Symbols & Pictographs, Emoticons, Transport, Supplemental
        "\u2600-\u27bf"  # Misc Symbols & Dingbats
        "\ufe0f"  # Emoji variation selector
        "]"
    )
    matches = emoji_re.findall(readme)
    assert matches == [], f"Decorative emojis found in README.md: {matches}"
