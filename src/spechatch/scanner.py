"""Deterministic, read-only brownfield repository scanner."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from spechatch.config import (
    CommandEntrypointConfig,
    CommandsConfig,
    CommandTargetConfig,
    ProjectConfig,
    TestRunnerConfig,
    default_project_config,
)

_MAKEFILE_TARGET_RE = re.compile(r"^([a-zA-Z0-9][a-zA-Z0-9_.-]*)\s*:(?![=:])")
_JUSTFILE_RECIPE_RE = re.compile(r"^@?([a-zA-Z0-9][a-zA-Z0-9_.-]*)(?:\s+[^:=]+)?\s*:(?!=)")
_KNOWN_MAKE_TARGETS: dict[str, tuple[str, bool]] = {
    "check": ("Run full quality gate (lint, typecheck, test)", True),
    "test": ("Run test suite", False),
    "lint": ("Run linters and format checks", False),
    "format": ("Auto-fix lint issues and format code", False),
    "typecheck": ("Run static type checking", False),
    "bump-version": ("Bump SemVer across project manifests", False),
    "build-wheel": ("Build Python distribution wheel", False),
    "build": ("Build project artifacts", False),
}


class RepoScanResult(BaseModel):
    """Structured summary produced by scanning a repository statically."""

    project_name: str
    languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    package_managers: list[str] = Field(default_factory=list)
    detected_runners: dict[str, TestRunnerConfig] = Field(default_factory=dict)
    detected_entrypoints: list[CommandEntrypointConfig] = Field(default_factory=list)
    existing_specs_dir: str | None = None
    existing_roadmap_file: str | None = None


def _read_text_safe(path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _collect_pyproject_deps(data: dict[str, Any]) -> set[str]:
    deps: set[str] = set()
    project = data.get("project")
    if isinstance(project, dict):
        for dep in project.get("dependencies", []) or []:
            if isinstance(dep, str):
                deps.add(re.split(r"[<>=!~;\[\s]", dep, maxsplit=1)[0].lower())
        opt = project.get("optional-dependencies", {}) or {}
        if isinstance(opt, dict):
            for group_deps in opt.values():
                for dep in group_deps or []:
                    if isinstance(dep, str):
                        deps.add(re.split(r"[<>=!~;\[\s]", dep, maxsplit=1)[0].lower())

    dep_groups = data.get("dependency-groups", {}) or {}
    if isinstance(dep_groups, dict):
        for group_deps in dep_groups.values():
            for dep in group_deps or []:
                if isinstance(dep, str):
                    deps.add(re.split(r"[<>=!~;\[\s]", dep, maxsplit=1)[0].lower())
    return deps


def _scan_python(root: Path, result: RepoScanResult) -> None:
    pyproject_text = _read_text_safe(root / "pyproject.toml")
    if pyproject_text is None:
        return

    try:
        data = tomllib.loads(pyproject_text)
    except tomllib.TOMLDecodeError:
        return

    if "Python" not in result.languages:
        result.languages.append("Python")

    project = data.get("project")
    if isinstance(project, dict):
        name = project.get("name")
        if isinstance(name, str) and name.strip():
            result.project_name = name.strip()

    uses_uv = (root / "uv.lock").is_file() or "uv_build" in pyproject_text
    if uses_uv and "uv" not in result.package_managers:
        result.package_managers.append("uv")

    deps = _collect_pyproject_deps(data)
    if "fastapi" in deps and "FastAPI" not in result.frameworks:
        result.frameworks.append("FastAPI")
    if "pydantic-settings" in deps and "pydantic-settings" not in result.frameworks:
        result.frameworks.append("pydantic-settings")
    elif "pydantic" in deps and "Pydantic" not in result.frameworks:
        result.frameworks.append("Pydantic")

    if "pytest" in deps or (root / "tests").is_dir():
        prefix = "uv run " if uses_uv else ""
        result.detected_runners["pytest"] = TestRunnerConfig(
            command=f"{prefix}pytest {{targets}} --junitxml={{report}}"
        )


def _scan_node(root: Path, result: RepoScanResult) -> None:
    candidates = [("", root / "package.json"), ("web", root / "web" / "package.json")]
    for subdir, pkg_path in candidates:
        pkg_text = _read_text_safe(pkg_path)
        if pkg_text is None:
            continue
        try:
            data = json.loads(pkg_text)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue

        if not subdir and result.project_name == root.name:
            name = data.get("name")
            if isinstance(name, str) and name.strip():
                result.project_name = name.strip()

        all_deps: set[str] = set()
        for key in ("dependencies", "devDependencies"):
            section = data.get(key)
            if isinstance(section, dict):
                all_deps.update(k.lower() for k in section)

        lang = "TypeScript" if "typescript" in all_deps else "JavaScript"
        if lang not in result.languages:
            result.languages.append(lang)

        if "npm" not in result.package_managers:
            result.package_managers.append("npm")

        for pkg_name, label in (("react", "React"), ("vite", "Vite"), ("next", "Next.js")):
            if pkg_name in all_deps and label not in result.frameworks:
                result.frameworks.append(label)

        npm_prefix = f"npm --prefix {subdir} " if subdir else "npm "
        if "vitest" in all_deps and "vitest" not in result.detected_runners:
            result.detected_runners["vitest"] = TestRunnerConfig(
                command=f"{npm_prefix}test -- --run {{targets}} --reporter=junit --outputFile={{report}}"
            )
        elif "jest" in all_deps and "jest" not in result.detected_runners:
            result.detected_runners["jest"] = TestRunnerConfig(
                command=f"{npm_prefix}test -- {{targets}}"
            )

        if "@playwright/test" in all_deps and "playwright" not in result.detected_runners:
            result.detected_runners["playwright"] = TestRunnerConfig(
                command=f"{npm_prefix}run test:e2e -- {{targets}}"
            )


def _scan_go_and_rust(root: Path, result: RepoScanResult) -> None:
    if (root / "go.mod").is_file():
        if "Go" not in result.languages:
            result.languages.append("Go")
        result.detected_runners.setdefault("go", TestRunnerConfig(command="go test {targets}"))

    if (root / "Cargo.toml").is_file():
        if "Rust" not in result.languages:
            result.languages.append("Rust")
        if "cargo" not in result.package_managers:
            result.package_managers.append("cargo")
        result.detected_runners.setdefault(
            "cargo", TestRunnerConfig(command="cargo test {targets}")
        )


def _scan_makefile(root: Path, result: RepoScanResult) -> None:
    makefile_text = _read_text_safe(root / "Makefile")
    if makefile_text is None:
        return

    targets: dict[str, CommandTargetConfig] = {}
    for line in makefile_text.splitlines():
        if line.startswith(("\t", " ", "#", ".")):
            continue
        match = _MAKEFILE_TARGET_RE.match(line)
        if not match:
            continue
        name = match.group(1)
        if name == "help":
            continue
        desc, require_conf = _KNOWN_MAKE_TARGETS.get(name, ("", False))
        targets[name] = CommandTargetConfig(
            description=desc,
            require_confirmation=require_conf,
        )

    forbid_raw: list[str] = []
    if "pytest" in result.detected_runners:
        forbid_raw.append("pytest")
    if "lint" in targets:
        forbid_raw.append("ruff")
    if "typecheck" in targets:
        forbid_raw.append("mypy")

    result.detected_entrypoints.append(
        CommandEntrypointConfig(
            name="make",
            file="Makefile",
            invoke="make {target}",
            forbid_raw=forbid_raw,
            targets=targets,
        )
    )


def _scan_justfile(root: Path, result: RepoScanResult) -> None:
    just_file: str | None = None
    just_text: str | None = None
    for candidate in ("justfile", "Justfile"):
        text = _read_text_safe(root / candidate)
        if text is not None:
            just_file = candidate
            just_text = text
            break
    if just_file is None or just_text is None:
        return

    targets: dict[str, CommandTargetConfig] = {}
    for line in just_text.splitlines():
        if line.startswith(("\t", " ", "#", "[", "set ", "export ", "alias ", "import ")):
            continue
        match = _JUSTFILE_RECIPE_RE.match(line)
        if not match:
            continue
        name = match.group(1)
        if name in ("help", "default"):
            continue
        desc, require_conf = _KNOWN_MAKE_TARGETS.get(name, ("", False))
        targets[name] = CommandTargetConfig(
            description=desc,
            require_confirmation=require_conf,
        )

    forbid_raw: list[str] = []
    if "pytest" in result.detected_runners:
        forbid_raw.append("pytest")
    if "lint" in targets:
        forbid_raw.append("ruff")
    if "typecheck" in targets:
        forbid_raw.append("mypy")

    result.detected_entrypoints.append(
        CommandEntrypointConfig(
            name="just",
            file=just_file,
            invoke="just {target}",
            forbid_raw=forbid_raw,
            targets=targets,
        )
    )


def _scan_specs_layout(root: Path, result: RepoScanResult) -> None:
    if (root / "specs").is_dir():
        result.existing_specs_dir = "specs"
        if (root / "specs" / "ROADMAP.md").is_file():
            result.existing_roadmap_file = "specs/ROADMAP.md"
    if result.existing_roadmap_file is None and (root / "SPECS-ROADMAP.md").is_file():
        result.existing_roadmap_file = "SPECS-ROADMAP.md"


def scan_repository(root: Path) -> RepoScanResult:
    """Scan a repository directory statically without executing project code."""
    resolved = root.resolve()
    result = RepoScanResult(project_name=resolved.name or "project")

    _scan_python(resolved, result)
    _scan_node(resolved, result)
    _scan_go_and_rust(resolved, result)
    _scan_makefile(resolved, result)
    _scan_justfile(resolved, result)
    _scan_specs_layout(resolved, result)

    return result


def recommended_rule_packs(scan: RepoScanResult) -> list[str]:
    """Return Tier 2 tooling-invariant rule packs matching the scanned repository stack."""
    packs: list[str] = []
    langs = {lang.lower() for lang in scan.languages}
    pms = {pm.lower() for pm in scan.package_managers}

    if "python" in langs and "uv" in pms:
        packs.append("python-uv")
    if "typescript" in langs:
        packs.append("typescript-strict")
    if "go" in langs:
        packs.append("go-standard")
    if "rust" in langs:
        packs.append("rust-cargo")
    return packs


def build_config_from_scan(
    scan: RepoScanResult,
    *,
    project_override: str | None = None,
    auto_packs: bool = False,
) -> ProjectConfig:
    """Build a ProjectConfig pre-populated from a RepoScanResult."""
    project_name = project_override.strip() if project_override else scan.project_name
    config = default_project_config(project=project_name)

    if scan.existing_specs_dir:
        config.paths.specs_dir = scan.existing_specs_dir
        config.paths.constitution_file = f"{scan.existing_specs_dir}/constitution.md"
    if scan.existing_roadmap_file:
        config.paths.roadmap_file = scan.existing_roadmap_file

    if scan.detected_runners:
        config.tests.runners = dict(scan.detected_runners)

    if scan.detected_entrypoints:
        config.commands = CommandsConfig(
            strict=True,
            entrypoints=list(scan.detected_entrypoints),
        )

    if auto_packs:
        for pack in recommended_rule_packs(scan):
            if pack not in config.agents.rule_packs:
                config.agents.rule_packs.append(pack)

    return config
