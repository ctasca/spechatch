"""Built-in multi-manifest SemVer & CalVer version inspector and bumper for spechatch."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

_SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre>[0-9A-Za-z-]+)(?:\.(?P<prenum>\d+))?)?$"
)
_CALVER_RE = re.compile(r"^(?P<year>\d{4})\.(?P<month>\d{2})\.(?P<micro>\d+)$")
_EXPLICIT_VERSION_RE = re.compile(
    r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*|0\d)\.(?:0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
_PRE_LABEL_RE = re.compile(r"^[0-9A-Za-z-]+$")
_TOML_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_TOML_VERSION_LINE_RE = re.compile(r'^(\s*version\s*=\s*")([^"]+)(".*)$')
_README_BADGE_RE = re.compile(r"(badge/version-)([^-\s/)]+(?:--[^-\s/)]+)*)(-)")

_DEFAULT_MANIFESTS: tuple[str, ...] = (
    "pyproject.toml",
    "package.json",
    "package-lock.json",
    "Cargo.toml",
    "VERSION",
)


class VersionError(Exception):
    """Raised when project version detection, parsing, or bumping fails."""


@dataclass(frozen=True)
class VersionInfo:
    """Detected current version and discovered manifest files in a workspace."""

    version: str
    source: str
    manifests: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "source": self.source,
            "manifests": list(self.manifests),
        }


@dataclass(frozen=True)
class VersionBumpResult:
    """Result summary for `bump_project_version`."""

    previous: str
    current: str
    scheme: str
    updated_files: tuple[str, ...]
    dry_run: bool = False
    lock_synced: bool = False
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "previous": self.previous,
            "current": self.current,
            "scheme": self.scheme,
            "updated_files": list(self.updated_files),
            "dry_run": self.dry_run,
            "lock_synced": self.lock_synced,
            "warnings": list(self.warnings),
        }


def compute_next_semver(
    current: str,
    target: str = "patch",
    *,
    pre: str | None = None,
) -> str:
    """Compute the next SemVer string from `current` given `patch|minor|major|<explicit>`."""
    cleaned_target = target.strip()
    if (
        cleaned_target.startswith(("v", "V"))
        and len(cleaned_target) > 1
        and cleaned_target[1].isdigit()
    ):
        cleaned_target = cleaned_target[1:]

    if cleaned_target not in ("patch", "minor", "major"):
        if not _EXPLICIT_VERSION_RE.match(cleaned_target):
            raise VersionError(
                f"Invalid version target '{target}'. Expected 'patch', 'minor', 'major', "
                "or an explicit version like '1.2.3' or '1.2.3-rc.1'."
            )
        return cleaned_target

    if pre is not None:
        clean_pre = pre.strip()
        if not _PRE_LABEL_RE.match(clean_pre):
            raise VersionError(
                f"Invalid --pre label '{pre}'. Use alphanumeric characters or hyphens (e.g. 'rc', 'beta')."
            )
    else:
        clean_pre = None

    match = _SEMVER_RE.match(current.strip())
    if not match:
        raise VersionError(
            f"Current version '{current}' is not valid SemVer (X.Y.Z or X.Y.Z-pre.N). "
            "Pass an explicit version (e.g. '0.1.0') or use --calver."
        )

    major = int(match.group("major"))
    minor = int(match.group("minor"))
    patch = int(match.group("patch"))
    cur_pre = match.group("pre")
    cur_prenum = int(match.group("prenum")) if match.group("prenum") is not None else 0

    if clean_pre is not None:
        if cleaned_target == "patch" and cur_pre == clean_pre:
            return f"{major}.{minor}.{patch}-{clean_pre}.{cur_prenum + 1}"
        if cleaned_target == "major":
            return f"{major + 1}.0.0-{clean_pre}.1"
        if cleaned_target == "minor":
            return f"{major}.{minor + 1}.0-{clean_pre}.1"
        return f"{major}.{minor}.{patch + 1}-{clean_pre}.1"

    if cleaned_target == "major":
        return f"{major + 1}.0.0"
    if cleaned_target == "minor":
        return f"{major}.{minor + 1}.0"
    # patch: if currently on a pre-release, graduate to stable X.Y.Z
    if cur_pre is not None:
        return f"{major}.{minor}.{patch}"
    return f"{major}.{minor}.{patch + 1}"


def compute_next_calver(current: str, *, today: date | None = None) -> str:
    """Compute the next CalVer (`YYYY.MM.MICRO`) string for `today`."""
    ref = today or date.today()
    prefix = f"{ref.year:04d}.{ref.month:02d}"
    match = _CALVER_RE.match(current.strip())
    if match and int(match.group("year")) == ref.year and int(match.group("month")) == ref.month:
        return f"{prefix}.{int(match.group('micro')) + 1}"
    return f"{prefix}.0"


def _read_version_from_file(path: Path) -> str | None:
    name = path.name
    text = path.read_text(encoding="utf-8")
    if name == "pyproject.toml":
        data = tomllib.loads(text)
        ver = data.get("project", {}).get("version")
        return str(ver).strip() if isinstance(ver, str) and ver.strip() else None
    if name == "Cargo.toml":
        data = tomllib.loads(text)
        ver = data.get("package", {}).get("version")
        return str(ver).strip() if isinstance(ver, str) and ver.strip() else None
    if name in ("package.json", "package-lock.json"):
        data = json.loads(text)
        ver = data.get("version")
        return str(ver).strip() if isinstance(ver, str) and ver.strip() else None
    if name == "VERSION":
        first = text.strip().splitlines()[0].strip() if text.strip() else ""
        return first or None
    return None


def _rel_posix(path: Path, cwd: Path) -> str:
    try:
        return path.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def discover_manifests(cwd: Path, *, extra_files: list[str] | None = None) -> list[Path]:
    """Return ordered list of discovered manifest files in `cwd` (plus explicit `extra_files`)."""
    found: list[Path] = []
    seen: set[Path] = set()

    if extra_files:
        for raw in extra_files:
            p = Path(raw)
            resolved = p.resolve() if p.is_absolute() else (cwd / p).resolve()
            if not resolved.is_file():
                raise VersionError(f"Manifest file not found: {raw}")
            if resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
        return found

    for rel in _DEFAULT_MANIFESTS:
        candidate = (cwd / rel).resolve()
        if candidate.is_file() and candidate not in seen:
            seen.add(candidate)
            found.append(candidate)

    readme = (cwd / "README.md").resolve()
    if readme.is_file() and _README_BADGE_RE.search(readme.read_text(encoding="utf-8")):
        if readme not in seen:
            seen.add(readme)
            found.append(readme)

    return found


def detect_project_version(cwd: Path, *, extra_files: list[str] | None = None) -> VersionInfo:
    """Detect the current project version from discovered manifests."""
    manifests = discover_manifests(cwd, extra_files=extra_files)
    if not manifests:
        raise VersionError(
            "No supported version manifests found (pyproject.toml, package.json, Cargo.toml, VERSION). "
            "Pass --file PATH to target a manifest explicitly."
        )

    for m in manifests:
        ver = _read_version_from_file(m)
        if ver:
            return VersionInfo(
                version=ver,
                source=_rel_posix(m, cwd),
                manifests=tuple(_rel_posix(p, cwd) for p in manifests),
            )

    raise VersionError(
        "Found manifest file(s) but none declared a readable 'version' field: "
        + ", ".join(_rel_posix(p, cwd) for p in manifests)
    )


def _update_toml_section_version(text: str, section: str, new_version: str) -> tuple[str, bool]:
    lines = text.splitlines(keepends=True)
    in_section = False
    changed = False
    out: list[str] = []
    for line in lines:
        sec_match = _TOML_SECTION_RE.match(line)
        if sec_match:
            in_section = sec_match.group(1).strip() == section
            out.append(line)
            continue
        if in_section and not changed:
            ver_match = _TOML_VERSION_LINE_RE.match(line.rstrip("\r\n"))
            if ver_match:
                eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
                new_line = f"{ver_match.group(1)}{new_version}{ver_match.group(3)}{eol}"
                changed = new_line != line
                out.append(new_line)
                continue
        out.append(line)
    return "".join(out), changed


def _update_json_version(text: str, new_version: str, *, is_lock: bool = False) -> tuple[str, bool]:
    data = json.loads(text)
    changed = False
    if data.get("version") != new_version:
        data["version"] = new_version
        changed = True
    if (
        is_lock
        and isinstance(data.get("packages"), dict)
        and isinstance(data["packages"].get(""), dict)
    ):
        if data["packages"][""].get("version") != new_version:
            data["packages"][""]["version"] = new_version
            changed = True
    if not changed:
        return text, False
    return json.dumps(data, indent=2) + "\n", True


def _update_readme_badge(text: str, new_version: str) -> tuple[str, bool]:
    # Shields.io uses '--' to escape literal hyphens in badge segments
    escaped = new_version.replace("-", "--")
    updated, count = _README_BADGE_RE.subn(rf"\g<1>{escaped}\g<3>", text)
    return updated, (count > 0 and updated != text)


def _apply_manifest_update(path: Path, new_version: str) -> tuple[str, bool]:
    text = path.read_text(encoding="utf-8")
    name = path.name
    if name == "pyproject.toml":
        return _update_toml_section_version(text, "project", new_version)
    if name == "Cargo.toml":
        return _update_toml_section_version(text, "package", new_version)
    if name == "package.json":
        return _update_json_version(text, new_version, is_lock=False)
    if name == "package-lock.json":
        return _update_json_version(text, new_version, is_lock=True)
    if name == "VERSION":
        new_text = f"{new_version}\n"
        return new_text, new_text != text
    if name == "README.md":
        return _update_readme_badge(text, new_version)
    raise VersionError(f"Unsupported manifest file type: {path.name}")


def bump_project_version(
    cwd: Path,
    *,
    target: str = "patch",
    scheme: str = "semver",
    pre: str | None = None,
    extra_files: list[str] | None = None,
    dry_run: bool = False,
    no_lock: bool = False,
    today: date | None = None,
) -> VersionBumpResult:
    """Bump and synchronize the project's version across all discovered manifests."""
    info = detect_project_version(cwd, extra_files=extra_files)
    manifests = discover_manifests(cwd, extra_files=extra_files)

    if scheme == "calver":
        if target not in ("", "patch", "calver"):
            # Allow explicit override even when --calver is passed
            new_version = compute_next_semver(info.version, target)
        else:
            new_version = compute_next_calver(info.version, today=today)
    elif scheme == "semver":
        new_version = compute_next_semver(info.version, target, pre=pre)
    else:
        raise VersionError(f"Unknown versioning scheme '{scheme}'. Expected 'semver' or 'calver'.")

    updated_files: list[str] = []
    pyproject_updated = False
    for path in manifests:
        new_content, changed = _apply_manifest_update(path, new_version)
        if not changed:
            continue
        if not dry_run:
            with path.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(new_content)
        updated_files.append(_rel_posix(path, cwd))
        if path.name == "pyproject.toml":
            pyproject_updated = True

    lock_synced = False
    warnings: list[str] = []
    uv_lock = (cwd / "uv.lock").resolve()
    if pyproject_updated and uv_lock.is_file() and not no_lock:
        if dry_run:
            updated_files.append("uv.lock")
        elif shutil.which("uv"):
            proc = subprocess.run(
                ["uv", "lock", "--offline"],
                cwd=str(cwd),
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0:
                lock_synced = True
                updated_files.append("uv.lock")
            else:
                warnings.append(
                    "Could not refresh uv.lock offline; run 'uv lock' or 'uv sync' manually."
                )
        else:
            warnings.append("'uv' not found on PATH; skipped uv.lock synchronization.")

    return VersionBumpResult(
        previous=info.version,
        current=new_version,
        scheme=scheme,
        updated_files=tuple(updated_files),
        dry_run=dry_run,
        lock_synced=lock_synced,
        warnings=tuple(warnings),
    )
