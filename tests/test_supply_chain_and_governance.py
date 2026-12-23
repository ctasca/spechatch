from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"
_SHA_PIN_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
_DOCKER_DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}\b")


def _iter_uses(node: Any) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "uses" and isinstance(v, str):
                found.append(v.strip())
            else:
                found.extend(_iter_uses(v))
    elif isinstance(node, list):
        for item in node:
            found.extend(_iter_uses(item))
    return found


def test_github_workflows_pin_all_actions_by_commit_sha() -> None:
    """000126 (AC-1): Every `uses:` in .github/workflows/*.yml is pinned to a 40-char commit SHA."""
    workflow_files = sorted(WORKFLOWS_DIR.glob("*.yml"))
    names = {p.name for p in workflow_files}
    assert {"ci.yml", "release.yml", "codeql.yml", "scorecard.yml"}.issubset(names)

    for wf in workflow_files:
        data = yaml.safe_load(wf.read_text(encoding="utf-8"))
        assert isinstance(data, dict), f"Workflow {wf.name} did not parse to a mapping"
        assert "permissions" in data, f"Workflow {wf.name} must declare top-level permissions"
        uses_refs = _iter_uses(data)
        assert uses_refs, f"Workflow {wf.name} has no `uses:` entries"
        for ref in uses_refs:
            assert _SHA_PIN_RE.match(ref), (
                f"Unpinned GitHub Action '{ref}' in {wf.name}; pin to a 40-char commit SHA"
            )


_PIP_HASH_RE = re.compile(r"--hash=sha256:[0-9a-f]{64}\b")


def _extract_uv_install_block(dockerfile_text: str) -> str:
    """Extract the `RUN printf ... | pip install --no-cache-dir --require-hashes ...` block."""
    lines = dockerfile_text.splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line.strip().startswith("RUN printf ")),
        None,
    )
    assert start is not None, "Expected hash-pinned `RUN printf ...` uv install block"
    end = next(
        (
            i
            for i in range(start, len(lines))
            if "pip install --no-cache-dir --require-hashes" in lines[i]
        ),
        None,
    )
    assert end is not None, "Expected `--require-hashes` in uv pip install block"
    return "\n".join(lines[start : end + 1])


def test_dockerfile_pins_all_images_by_sha256_digest() -> None:
    """000126 (AC-2) & 000131 (AC-1): Dockerfile pins FROM by digest and hash-pins uv without ghcr.io."""
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    from_lines = [
        line.strip() for line in dockerfile.splitlines() if line.strip().startswith("FROM ")
    ]
    assert from_lines, "Dockerfile must declare at least one FROM instruction"
    for line in from_lines:
        assert _DOCKER_DIGEST_RE.search(line), f"Unpinned FROM image in Dockerfile: {line}"

    uv_block = _extract_uv_install_block(dockerfile)
    assert "uv==0.10.4" in uv_block
    assert "--require-hashes" in uv_block
    hashes = _PIP_HASH_RE.findall(uv_block)
    assert len(hashes) >= 4, f"Expected multi-arch PyPI SHA-256 hashes for uv, got {len(hashes)}"
    assert "ghcr.io" not in dockerfile


def test_incubator_init_dockerfile_matches_root_dockerfile_pins() -> None:
    """HF-0025 & 000131 (AC-2): Generated incubator Dockerfile shares root FROM digest and hash-pinned uv block."""
    from spechatch.incubator_init import render_incubator_dockerfile

    root_text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    root_lines = [line.strip() for line in root_text.splitlines()]
    root_from = next(line for line in root_lines if line.startswith("FROM "))
    root_uv_block = _extract_uv_install_block(root_text)

    generated, _pkg = render_incubator_dockerfile()
    gen_lines = [line.strip() for line in generated.splitlines()]
    gen_from = next(line for line in gen_lines if line.startswith("FROM "))
    gen_uv_block = _extract_uv_install_block(generated)

    assert _DOCKER_DIGEST_RE.search(gen_from), f"Unpinned FROM in incubator_init: {gen_from}"
    assert gen_from == root_from
    assert gen_uv_block == root_uv_block
    assert "ghcr.io" not in generated


def test_codeql_sast_and_release_provenance_workflows() -> None:
    """000126 (AC-3): codeql.yml analyzes Python/JS; release.yml attests provenance & publishes."""
    codeql_raw = (WORKFLOWS_DIR / "codeql.yml").read_text(encoding="utf-8")
    codeql = yaml.safe_load(codeql_raw)
    uses_codeql = _iter_uses(codeql)
    assert any(u.startswith("github/codeql-action/init@") for u in uses_codeql)
    assert any(u.startswith("github/codeql-action/analyze@") for u in uses_codeql)
    assert "python" in codeql_raw
    assert "javascript-typescript" in codeql_raw

    release = yaml.safe_load((WORKFLOWS_DIR / "release.yml").read_text(encoding="utf-8"))
    uses_release = _iter_uses(release)
    assert any(u.startswith("actions/attest-build-provenance@") for u in uses_release)
    assert any(u.startswith("pypa/gh-action-pypi-publish@") for u in uses_release)
    assert release["jobs"]["build"]["permissions"]["attestations"] == "write"
    assert release["jobs"]["build"]["permissions"]["id-token"] == "write"
    assert release["jobs"]["publish-pypi"]["permissions"]["id-token"] == "write"


def test_openssf_scorecard_workflow_publishes_and_uploads_sarif() -> None:
    """000128 (AC-1, AC-2): scorecard.yml pins actions, publishes results, and uploads SARIF."""
    sc_path = WORKFLOWS_DIR / "scorecard.yml"
    assert sc_path.is_file(), "Missing .github/workflows/scorecard.yml"
    sc = yaml.safe_load(sc_path.read_text(encoding="utf-8"))

    # YAML 1.1 parses `on:` as boolean True
    triggers = sc.get("on", sc.get(True, {}))
    assert "main" in triggers["push"]["branches"]
    assert "branch_protection_rule" in triggers
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers

    job = sc["jobs"]["analysis"]
    assert job["permissions"]["contents"] == "read"
    assert job["permissions"]["id-token"] == "write"
    assert job["permissions"]["security-events"] == "write"

    steps = job["steps"]
    checkout_step = next(s for s in steps if str(s.get("uses", "")).startswith("actions/checkout@"))
    assert checkout_step.get("with", {}).get("persist-credentials") is False

    sc_step = next(s for s in steps if str(s.get("uses", "")).startswith("ossf/scorecard-action@"))
    assert sc_step["with"]["publish_results"] is True
    assert sc_step["with"]["results_format"] == "sarif"
    assert sc_step["with"]["results_file"] == "results.sarif"

    upload_step = next(
        s for s in steps if str(s.get("uses", "")).startswith("github/codeql-action/upload-sarif@")
    )
    assert upload_step["with"]["sarif_file"] == "results.sarif"


def test_openssf_badge_and_governance_files_present() -> None:
    """000126 (AC-4): README displays OpenSSF Best Practices badge and governance files exist."""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "https://www.bestpractices.dev/projects/18542/badge" in readme
    assert "https://www.bestpractices.dev/projects/18542" in readme

    for rel in ("AGENTS.md", "GOVERNANCE.md", "SUPPORT.md", ".github/CODEOWNERS"):
        path = REPO_ROOT / rel
        assert path.is_file(), f"Missing required governance/AI-readiness file: {rel}"
        assert path.read_text(encoding="utf-8").strip(), f"File {rel} must not be empty"
