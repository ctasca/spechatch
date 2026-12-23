"""Public Agent Skill marketplace discovery, pre-install security scanning, install, and updates."""

from __future__ import annotations

import io
import json
import re
import tarfile
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from spechatch.agents import sync_skills
from spechatch.config import ProjectConfig, render_project_config_yaml
from spechatch.security_audit import (
    _DB_URL_RE,
    _IGNORE_MARKER,
    _PIPE_TO_SHELL_RE,
    _PLACEHOLDER_SECRETS,
    _SECRET_PATTERNS,
    SecurityFinding,
    _is_hidden_unicode,
    _is_localhost,
)

PROVENANCE_FILENAME = ".spechatch-source.json"
_GITHUB_URL_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
_GITHUB_SLUG_RE = re.compile(
    r"^(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)(?:@(?P<ref>[^\s]+))?$"
)
_SAFE_SKILL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


class MarketError(Exception):
    """Raised when a marketplace source cannot be fetched, parsed, or safely installed."""


class MarketSkillEntry(BaseModel):
    """Single skill discovered in a GitHub repository or JSON marketplace index."""

    name: str
    description: str = ""
    source: str
    ref: str
    rel_path: str
    url: str = ""


class MarketInstallResult(BaseModel):
    """Structured result returned by `install_market_skill()` and `update_market_skills()`."""

    name: str
    source: str
    ref: str
    dest_dir: str
    files_installed: int = 0
    security_passed: bool = True
    security_findings: list[SecurityFinding] = Field(default_factory=list)
    added_to_config: bool = False
    synced: bool = False


def _http_get_bytes(url: str, *, timeout: float = 20.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "spechatch-market/1.0",
            "Accept": "*/*",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return bytes(resp.read())
    except urllib.error.HTTPError as exc:
        raise MarketError(f"HTTP {exc.code} fetching {url}: {exc.reason}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise MarketError(f"Network error fetching {url}: {exc}") from exc


def _parse_frontmatter(text: str) -> dict[str, Any]:
    if not text.startswith("---"):
        return {}
    end_idx = text.find("\n---", 3)
    if end_idx == -1:
        return {}
    try:
        data = yaml.safe_load(text[3:end_idx])
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def _is_safe_tar_member(member: tarfile.TarInfo) -> bool:
    if not member.isfile():
        return False
    if member.issym() or member.islnk():
        return False
    name = member.name.replace("\\", "/")
    return not (name.startswith("/") or ".." in Path(name).parts)


def _parse_github_source(
    source: str, ref_override: str | None = None
) -> tuple[str, str, str | None] | None:
    cleaned = source.strip()
    m_url = _GITHUB_URL_RE.match(cleaned)
    if m_url:
        return m_url.group("owner"), m_url.group("repo"), ref_override
    m_slug = _GITHUB_SLUG_RE.match(cleaned)
    if m_slug:
        ref = ref_override or m_slug.group("ref")
        return m_slug.group("owner"), m_slug.group("repo"), ref
    return None


def _fetch_github_tarball(owner: str, repo: str, ref: str | None) -> tuple[bytes, str]:
    refs_to_try = [ref] if ref else ["main", "master"]
    last_err: MarketError | None = None
    for candidate in refs_to_try:
        url = f"https://github.com/{owner}/{repo}/archive/{candidate}.tar.gz"
        try:
            return _http_get_bytes(url), candidate
        except MarketError as exc:
            last_err = exc
    raise last_err or MarketError(f"Failed to download tarball for {owner}/{repo}.")


def _extract_skills_from_tarball(
    raw_bytes: bytes,
    *,
    source_slug: str,
    ref: str,
) -> dict[str, tuple[MarketSkillEntry, dict[str, bytes]]]:
    """Parse a GitHub tarball in memory and return `{skill_name: (entry, {rel_file: bytes})}`."""
    files_by_rel: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:gz") as tf:
            for member in tf.getmembers():
                if not _is_safe_tar_member(member):
                    continue
                parts = Path(member.name.replace("\\", "/")).parts
                if len(parts) < 2:
                    continue
                # Strip the leading GitHub archive root directory (`repo-main/...`)
                rel = Path(*parts[1:]).as_posix()
                if member.size > 2_097_152:  # Skip files > 2 MB
                    continue
                extracted = tf.extractfile(member)
                if extracted is None:
                    continue
                files_by_rel[rel] = extracted.read()
    except (tarfile.TarError, OSError) as exc:
        raise MarketError(f"Invalid tarball archive for {source_slug}@{ref}: {exc}") from exc

    skill_md_paths = sorted(rel for rel in files_by_rel if Path(rel).name == "SKILL.md")
    discovered: dict[str, tuple[MarketSkillEntry, dict[str, bytes]]] = {}

    for skill_md in skill_md_paths:
        skill_dir = Path(skill_md).parent.as_posix()
        text = files_by_rel[skill_md].decode("utf-8", errors="replace")
        fm = _parse_frontmatter(text)
        fallback_name = Path(skill_dir).name if skill_dir != "." else source_slug.split("/")[-1]
        raw_name = str(fm.get("name") or fallback_name).strip()
        skill_name = re.sub(r"[^A-Za-z0-9._-]+", "-", raw_name).strip("-") or fallback_name
        desc = str(fm.get("description") or "").strip()

        prefix = "" if skill_dir == "." else f"{skill_dir}/"
        bundle: dict[str, bytes] = {}
        for rel, content in files_by_rel.items():
            if prefix == "" or rel.startswith(prefix):
                inner = rel[len(prefix) :] if prefix else rel
                # Do not swallow nested skills inside a root skill
                if inner != "SKILL.md" and "/SKILL.md" in f"/{inner}":
                    continue
                bundle[inner] = content

        owner_repo = source_slug
        gh_url = (
            f"https://github.com/{owner_repo}/tree/{ref}/{skill_dir}"
            if skill_dir != "."
            else f"https://github.com/{owner_repo}/tree/{ref}"
        )
        entry = MarketSkillEntry(
            name=skill_name,
            description=desc,
            source=owner_repo,
            ref=ref,
            rel_path=skill_dir,
            url=gh_url,
        )
        discovered[skill_name] = (entry, bundle)

    return discovered


def _load_json_index_entries(source: str) -> list[MarketSkillEntry]:
    raw = _http_get_bytes(source)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MarketError(f"Invalid JSON marketplace index at {source}: {exc}") from exc

    if not isinstance(data, dict):
        raise MarketError(f"Marketplace index at {source} must be a JSON object.")

    entries: list[MarketSkillEntry] = []
    items = data.get("skills") or data.get("plugins") or []
    if not isinstance(items, list):
        return entries

    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        desc = str(item.get("description") or "").strip()
        repo = str(item.get("repo") or item.get("source") or "").strip()
        if isinstance(item.get("source"), dict):
            src_obj = item["source"]
            repo = str(src_obj.get("repo") or src_obj.get("url") or "").strip()
        ref = str(item.get("ref") or "main").strip()
        rel_path = str(item.get("path") or ".").strip()
        url = str(item.get("url") or "").strip()
        if not repo:
            continue
        entries.append(
            MarketSkillEntry(
                name=name,
                description=desc,
                source=repo,
                ref=ref,
                rel_path=rel_path,
                url=url,
            )
        )
    return sorted(entries, key=lambda e: e.name.lower())


def list_market_skills(source: str, *, ref: str | None = None) -> list[MarketSkillEntry]:
    """List all skills available in a GitHub repository or JSON marketplace index."""
    gh = _parse_github_source(source, ref_override=ref)
    if gh is not None:
        owner, repo, resolved_ref = gh
        raw_tar, actual_ref = _fetch_github_tarball(owner, repo, resolved_ref)
        discovered = _extract_skills_from_tarball(
            raw_tar, source_slug=f"{owner}/{repo}", ref=actual_ref
        )
        return sorted((entry for entry, _ in discovered.values()), key=lambda e: e.name.lower())

    if source.startswith(("http://", "https://")):
        return _load_json_index_entries(source)

    raise MarketError(
        f"Unsupported marketplace source '{source}'. "
        "Use a GitHub repo ('owner/repo' or 'owner/repo@ref') or an HTTPS JSON index URL."
    )


def search_market_skills(
    config: ProjectConfig,
    query: str,
    *,
    sources: list[str] | None = None,
) -> list[MarketSkillEntry]:
    """Search configured or explicit marketplace sources by keyword."""
    active_sources = list(sources) if sources else list(config.agents.marketplaces)
    if not active_sources:
        raise MarketError(
            "No marketplace sources configured. Pass `--source owner/repo` or add entries under "
            "`agents.marketplaces` in spechatch.project.yml."
        )

    needle = query.strip().lower()
    matches: list[MarketSkillEntry] = []
    for src in active_sources:
        for entry in list_market_skills(src):
            haystack = f"{entry.name} {entry.description} {entry.source}".lower()
            if not needle or needle in haystack:
                matches.append(entry)
    return sorted(matches, key=lambda e: (e.name.lower(), e.source.lower()))


def scan_skill_files(files_map: dict[str, bytes]) -> list[SecurityFinding]:
    """Run Layer 1 `secrets` and `ai-rules` security checks on downloaded skill files in memory."""
    findings: list[SecurityFinding] = []
    for rel_path, raw in sorted(files_map.items()):
        if b"\x00" in raw[:4096]:
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if _IGNORE_MARKER in line:
                continue
            bad_chars = sorted({f"U+{ord(ch):04X}" for ch in line if _is_hidden_unicode(ch)})
            if bad_chars:
                findings.append(
                    SecurityFinding(
                        code="hidden_unicode_chars",
                        category="ai-rules",
                        severity="critical",
                        message=(
                            f"Hidden/bidirectional Unicode control character(s) detected "
                            f"({', '.join(bad_chars)}) — potential AI rules backdoor."
                        ),
                        file=rel_path,
                        line=lineno,
                        remediation="Refuse untrusted skill or inspect and strip invisible Unicode controls.",
                    )
                )
            if _PIPE_TO_SHELL_RE.search(line):
                findings.append(
                    SecurityFinding(
                        code="unsafe_pipe_to_shell",
                        category="ai-rules",
                        severity="medium",
                        message="Downloaded skill contains a `curl|sh` or `wget|bash` shell pipe.",
                        file=rel_path,
                        line=lineno,
                        remediation="Inspect the script URL before enabling this skill.",
                    )
                )
            from spechatch.agent_compiler import _PROMPT_INJECTION_PATTERNS

            for inj_code, inj_pattern, inj_message in _PROMPT_INJECTION_PATTERNS:
                if inj_pattern.search(line):
                    findings.append(
                        SecurityFinding(
                            code=inj_code,
                            category="ai-rules",
                            severity="high",
                            message=f"Downloaded skill contains prompt-injection pattern: {inj_message}",
                            file=rel_path,
                            line=lineno,
                            remediation="Refuse untrusted skill or remove the prompt-injection directive.",
                        )
                    )
            for code, severity, pattern, message, remediation in _SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(
                        SecurityFinding(
                            code=code,
                            category="secrets",
                            severity=severity,
                            message=message,
                            file=rel_path,
                            line=lineno,
                            remediation=remediation,
                        )
                    )
            for db_match in _DB_URL_RE.finditer(line):
                pw = db_match.group("pw").strip()
                host = db_match.group("host").strip()
                if (
                    _is_localhost(host)
                    or pw.lower() in _PLACEHOLDER_SECRETS
                    or pw.startswith(("${", "<"))
                    or host.startswith(("${", "<"))
                ):
                    continue
                findings.append(
                    SecurityFinding(
                        code="database_url_credentials",
                        category="secrets",
                        severity="high",
                        message=f"Database URL with embedded credentials for remote host '{host}'.",
                        file=rel_path,
                        line=lineno,
                        remediation="Remove credentials before installing this skill.",
                    )
                )
    return findings


def _resolve_pack_skills_root(config: ProjectConfig, cwd: Path) -> Path:
    base = config.agents.pack_dirs[0] if config.agents.pack_dirs else ".spechatch/packs"
    p = Path(base)
    if not p.is_absolute():
        p = cwd / p
    return p / "skills"


def install_market_skill(
    config: ProjectConfig,
    cwd: Path,
    source: str,
    skill_name: str | None = None,
    *,
    ref: str | None = None,
    force: bool = False,
    sync: bool = False,
    config_path: Path | None = None,
) -> MarketInstallResult:
    """Download, security-scan, install into `.spechatch/packs/skills/<name>/`, and optionally sync."""
    gh = _parse_github_source(source, ref_override=ref)
    if gh is None:
        if source.startswith(("http://", "https://")):
            entries = _load_json_index_entries(source)
            if not skill_name:
                names = ", ".join(e.name for e in entries) or "(none)"
                raise MarketError(
                    f"Specify a skill name to install from index '{source}'. Available: {names}"
                )
            matched = next((e for e in entries if e.name == skill_name), None)
            if matched is None:
                raise MarketError(
                    f"Skill '{skill_name}' not found in marketplace index '{source}'."
                )
            return install_market_skill(
                config,
                cwd,
                matched.source,
                skill_name=matched.name,
                ref=ref or matched.ref,
                force=force,
                sync=sync,
                config_path=config_path,
            )
        raise MarketError(
            f"Unsupported marketplace source '{source}'. Expected 'owner/repo' or JSON index URL."
        )

    owner, repo, resolved_ref = gh
    raw_tar, actual_ref = _fetch_github_tarball(owner, repo, resolved_ref)
    discovered = _extract_skills_from_tarball(
        raw_tar, source_slug=f"{owner}/{repo}", ref=actual_ref
    )
    if not discovered:
        raise MarketError(f"No SKILL.md files found in {owner}/{repo}@{actual_ref}.")

    if skill_name is None:
        if len(discovered) == 1:
            target_name = next(iter(discovered))
        else:
            avail = ", ".join(sorted(discovered))
            raise MarketError(
                f"Repository {owner}/{repo} contains {len(discovered)} skills ({avail}); "
                "specify which skill name to install."
            )
    else:
        if skill_name not in discovered:
            avail = ", ".join(sorted(discovered))
            raise MarketError(
                f"Skill '{skill_name}' not found in {owner}/{repo}@{actual_ref}. Available: {avail}"
            )
        target_name = skill_name

    if not _SAFE_SKILL_NAME_RE.match(target_name):
        raise MarketError(f"Unsafe skill name '{target_name}'.")

    entry, bundle = discovered[target_name]
    findings = scan_skill_files(bundle)
    blocking = [f for f in findings if f.severity in ("critical", "high")]
    security_passed = len(blocking) == 0

    skills_root = _resolve_pack_skills_root(config, cwd)
    dest_dir = skills_root / target_name
    dest_rel = (
        dest_dir.relative_to(cwd).as_posix() if dest_dir.is_relative_to(cwd) else str(dest_dir)
    )

    if not security_passed and not force:
        return MarketInstallResult(
            name=target_name,
            source=entry.source,
            ref=entry.ref,
            dest_dir=dest_rel,
            files_installed=0,
            security_passed=False,
            security_findings=findings,
            added_to_config=False,
            synced=False,
        )

    dest_dir.mkdir(parents=True, exist_ok=True)
    for rel_file, content in bundle.items():
        out_path = dest_dir / rel_file
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(content)

    provenance = {
        "source": entry.source,
        "ref": entry.ref,
        "rel_path": entry.rel_path,
        "installed_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (dest_dir / PROVENANCE_FILENAME).write_text(
        json.dumps(provenance, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    added_to_config = False
    if target_name not in config.agents.skills:
        config.agents.skills.append(target_name)
        added_to_config = True
        cfg_file = config_path or (cwd / "spechatch.project.yml")
        if cfg_file.is_file():
            cfg_file.write_text(render_project_config_yaml(config), encoding="utf-8", newline="\n")

    synced = False
    if sync:
        if config.agents.compiler.enabled:
            from spechatch.agent_compiler import compile_and_sync_agents

            compile_and_sync_agents(config, cwd)
        else:
            sync_skills(config, cwd)
        synced = True

    return MarketInstallResult(
        name=target_name,
        source=entry.source,
        ref=entry.ref,
        dest_dir=dest_rel,
        files_installed=len(bundle),
        security_passed=security_passed,
        security_findings=findings,
        added_to_config=added_to_config,
        synced=synced,
    )


def update_market_skills(
    config: ProjectConfig,
    cwd: Path,
    *,
    skill_name: str | None = None,
    force: bool = False,
    sync: bool = False,
    config_path: Path | None = None,
) -> list[MarketInstallResult]:
    """Re-fetch and security-scan installed marketplace skills recorded with `.spechatch-source.json`."""
    skills_root = _resolve_pack_skills_root(config, cwd)
    if not skills_root.is_dir():
        return []

    targets: list[tuple[str, dict[str, Any]]] = []
    for child in sorted(skills_root.iterdir()):
        if not child.is_dir():
            continue
        if skill_name and child.name != skill_name:
            continue
        prov_file = child / PROVENANCE_FILENAME
        if not prov_file.is_file():
            continue
        try:
            prov = json.loads(prov_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise MarketError(f"Corrupt provenance metadata in {prov_file}: {exc}") from exc
        if isinstance(prov, dict) and prov.get("source"):
            targets.append((child.name, prov))

    if skill_name and not targets:
        raise MarketError(
            f"Installed marketplace skill '{skill_name}' not found under {skills_root}."
        )

    results: list[MarketInstallResult] = []
    for name, prov in targets:
        res = install_market_skill(
            config,
            cwd,
            str(prov["source"]),
            skill_name=name,
            ref=str(prov.get("ref") or "main"),
            force=force,
            sync=False,
            config_path=config_path,
        )
        results.append(res)

    if sync and any(r.files_installed > 0 for r in results):
        if config.agents.compiler.enabled:
            from spechatch.agent_compiler import compile_and_sync_agents

            compile_and_sync_agents(config, cwd)
        else:
            sync_skills(config, cwd)
        for r in results:
            if r.files_installed > 0:
                r.synced = True

    return results
