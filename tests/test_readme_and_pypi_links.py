"""Offline regression tests for Spec 000147: README.md and PyPI [project.urls] guide deep links."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
README_PATH = REPO_ROOT / "README.md"
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"

REQUIRED_GUIDE_URLS: tuple[str, ...] = (
    "https://spechatch.dev/guides/spec-driven-development-tools-compared/",
    "https://spechatch.dev/guides/sync-cursor-claude-copilot-rules/",
    "https://spechatch.dev/guides/prevent-ai-coding-agent-drift/",
    "https://spechatch.dev/guides/retrospectives-and-planning-poker/",
)


def test_readme_contains_featured_spechatch_dev_guide_deep_links() -> None:
    """000147 (AC-1): README.md links directly to all four core spechatch.dev guides."""
    readme = README_PATH.read_text(encoding="utf-8")

    for url in REQUIRED_GUIDE_URLS:
        pattern = re.compile(r"\[[^\]]+\]\(" + re.escape(url) + r"\)")
        assert pattern.search(readme), f"Missing descriptive Markdown link for {url} in README.md"

    # Existing GitHub docs links and version badge remain intact
    assert "https://github.com/ctasca/spechatch/blob/main/docs/cli-reference.md" in readme
    assert "https://img.shields.io/badge/version-" in readme


def test_pyproject_project_urls_contains_guide_deep_links() -> None:
    """000147 (AC-2, AC-3): pyproject.toml [project.urls] exposes canonical HTTPS guide links."""
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    urls: dict[str, str] = data["project"]["urls"]

    assert urls["Homepage"] == "https://spechatch.dev"
    assert urls["Documentation"] == "https://spechatch.dev/guides/getting-started/"
    assert urls["Repository"] == "https://github.com/ctasca/spechatch"
    assert urls["Issues"] == "https://github.com/ctasca/spechatch/issues"

    url_values = set(urls.values())
    for required in REQUIRED_GUIDE_URLS:
        assert required in url_values, f"Missing {required} in pyproject.toml [project.urls]"

    for label, target in urls.items():
        assert 1 <= len(label) <= 32, f"PyPI URL label too long ({len(label)} chars): {label!r}"
        parsed = urlparse(target)
        assert parsed.scheme == "https", f"Non-HTTPS URL for {label!r}: {target}"
        assert parsed.netloc, f"Missing host for {label!r}: {target}"
        assert " " not in target, f"Unexpected whitespace in URL for {label!r}: {target}"
        if target.startswith("https://spechatch.dev/guides/"):
            assert target.endswith("/"), f"Missing canonical trailing slash: {target}"
