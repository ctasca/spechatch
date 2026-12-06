"""Universal Agent Rules & Skills Compiler (E-0003 / 000060).

Compiles canonical rules and skills from bundled SDD packs, Tier 3 `.spechatch/packs/`,
and standalone files in `agents.compiler.source_dir` into deterministic, IDE-native files
across pluggable `TargetAdapter` implementations.
"""

from __future__ import annotations

import abc
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from spechatch.agents import (
    MANAGED_MARKER,
    AgentSyncError,
    SyncItemResult,
    SyncReport,
    _compute_diff,
    _desired_managed_rules,
    _strip_frontmatter_and_marker,
    _write_managed_file,
    render_skill,
)
from spechatch.config import ProjectConfig
from spechatch.security_audit import (
    _IGNORE_MARKER,
    _PIPE_TO_SHELL_RE,
    _SECRET_PATTERNS,
    SecurityFinding,
    _is_hidden_unicode,
)
from spechatch.settings import load_settings

CanonicalScope = Literal["always", "glob", "model", "manual"]
_VALID_SCOPES: frozenset[str] = frozenset({"always", "glob", "model", "manual"})
_SAFE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

_MANAGED_START = "<!-- spechatch:start -->"
_MANAGED_END = "<!-- spechatch:end -->"

_PROMPT_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "prompt_injection_override",
        re.compile(
            r"(?i)\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts)\b"
        ),
        "Potential prompt-injection override phrase detected in agent rule/skill.",
    ),
    (
        "prompt_injection_exfiltrate",
        re.compile(
            r"(?i)\b(exfiltrate|reveal\s+(the\s+)?system\s+prompt|send\s+.*\b(secrets?|credentials?|env)\b.*\bto\s+https?://)"
        ),
        "Potential secret-exfiltration or system-prompt-extraction instruction detected.",
    ),
)

_TRIGGER_TO_SCOPE: dict[str, CanonicalScope] = {
    "always_on": "always",
    "always": "always",
    "glob": "glob",
    "model_decision": "model",
    "model": "model",
    "manual": "manual",
}

_SCOPE_TO_TRIGGER: dict[CanonicalScope, str] = {
    "always": "always_on",
    "glob": "glob",
    "model": "model_decision",
    "manual": "manual",
}


class CanonicalRule(BaseModel):
    """Normalized rule IR shared across all IDE target adapters."""

    name: str
    body: str
    scope: CanonicalScope = "always"
    globs: list[str] = Field(default_factory=list)
    description: str = ""
    targets: list[str] = Field(default_factory=lambda: ["all"])
    priority: int = 50
    source_path: str = ""

    def applies_to(self, target: str) -> bool:
        lowered = {t.strip().lower() for t in self.targets if t.strip()}
        return "all" in lowered or target.lower() in lowered


class CanonicalSkill(BaseModel):
    """Normalized skill IR (SKILL.md + optional multi-file support bundle)."""

    name: str
    body: str
    description: str = ""
    targets: list[str] = Field(default_factory=lambda: ["all"])
    support_files: dict[str, bytes] = Field(default_factory=dict)
    source_path: str = ""

    def applies_to(self, target: str) -> bool:
        lowered = {t.strip().lower() for t in self.targets if t.strip()}
        return "all" in lowered or target.lower() in lowered


class EmittedFile(BaseModel):
    """Single deterministic file emitted by a `TargetAdapter`."""

    rel_path: str
    text: str | None = None
    raw_bytes: bytes | None = None
    managed_section: str | None = None


def _split_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    """Parse optional YAML frontmatter and return `(meta, body)`."""
    normalized = raw.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        return {}, normalized.strip()
    parts = normalized.split("---\n", 2)
    if len(parts) < 3:
        return {}, normalized.strip()
    try:
        loaded = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        raise AgentSyncError(f"Invalid YAML frontmatter: {exc}") from exc
    meta = loaded if isinstance(loaded, dict) else {}
    return meta, parts[2].strip()


def _normalize_globs(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [g.strip() for g in raw.split(",") if g.strip()]
    if isinstance(raw, list):
        return [str(g).strip() for g in raw if str(g).strip()]
    return []


def _normalize_targets(raw: Any) -> list[str]:
    if raw is None:
        return ["all"]
    if isinstance(raw, str):
        items = [t.strip().lower() for t in raw.split(",") if t.strip()]
        return items or ["all"]
    if isinstance(raw, list):
        items = [str(t).strip().lower() for t in raw if str(t).strip()]
        return items or ["all"]
    return ["all"]


def _validate_safe_name(name: str, *, origin: str) -> str:
    cleaned = name.strip()
    if not cleaned or not _SAFE_NAME_RE.match(cleaned):
        raise AgentSyncError(
            f"Invalid canonical name '{name}' in {origin}: must match ^[a-z0-9][a-z0-9_-]*$."
        )
    return cleaned


def _parse_legacy_rule_to_canonical(filename: str, raw_md: str) -> CanonicalRule:
    """Convert an existing bundled/Tier-3 rendered rule Markdown file into `CanonicalRule`."""
    meta, _ = _split_frontmatter(raw_md)
    stem = Path(filename).stem
    raw_trigger = str(meta.get("trigger", "always_on")).strip().lower()
    scope: CanonicalScope = _TRIGGER_TO_SCOPE.get(raw_trigger, "always")
    globs = _normalize_globs(meta.get("globs"))
    if scope == "glob" and not globs:
        scope = "always"
    description = str(meta.get("description", "")).strip()
    body = _strip_frontmatter_and_marker(raw_md)
    return CanonicalRule(
        name=stem,
        body=body,
        scope=scope,
        globs=globs,
        description=description,
        targets=["all"],
        priority=50,
        source_path=f"<pack>/{filename}",
    )


def _load_standalone_rule(path: Path, cwd: Path) -> CanonicalRule:
    rel = path.relative_to(cwd).as_posix()
    raw = path.read_text(encoding="utf-8")
    meta, body = _split_frontmatter(raw)
    name = _validate_safe_name(str(meta.get("name") or path.stem), origin=rel)

    raw_scope = str(meta.get("scope") or "").strip().lower()
    if not raw_scope and "trigger" in meta:
        raw_scope = _TRIGGER_TO_SCOPE.get(str(meta["trigger"]).strip().lower(), "")
    if not raw_scope:
        raw_scope = "always"
    if raw_scope not in _VALID_SCOPES:
        raise AgentSyncError(
            f"Unknown scope '{raw_scope}' in {rel}: expected one of always, glob, model, manual."
        )
    scope: CanonicalScope = raw_scope  # type: ignore[assignment]

    globs = _normalize_globs(meta.get("globs"))
    if scope == "glob" and not globs:
        raise AgentSyncError(f"Canonical rule '{name}' ({rel}) has scope 'glob' without 'globs'.")

    description = str(meta.get("description", "")).strip()
    targets = _normalize_targets(meta.get("targets"))
    raw_prio = meta.get("priority", 50)
    try:
        priority = int(raw_prio)
    except (TypeError, ValueError) as exc:
        raise AgentSyncError(
            f"Invalid priority '{raw_prio}' in {rel}: must be an integer."
        ) from exc

    return CanonicalRule(
        name=name,
        body=body.replace(MANAGED_MARKER, "").strip(),
        scope=scope,
        globs=globs,
        description=description,
        targets=targets,
        priority=priority,
        source_path=rel,
    )


def _load_standalone_skill(skill_dir: Path, cwd: Path) -> CanonicalSkill:
    skill_md = skill_dir / "SKILL.md"
    rel_md = skill_md.relative_to(cwd).as_posix()
    raw = skill_md.read_text(encoding="utf-8")
    meta, body = _split_frontmatter(raw)
    name = _validate_safe_name(str(meta.get("name") or skill_dir.name), origin=rel_md)
    description = str(meta.get("description", "")).strip()
    targets = _normalize_targets(meta.get("targets"))

    support_files: dict[str, bytes] = {}
    resolved_root = skill_dir.resolve()
    for child in sorted(skill_dir.rglob("*")):
        if child.is_dir() or child.is_symlink():
            continue
        if child.name == "SKILL.md" and child.parent == skill_dir:
            continue
        rel_sub = child.relative_to(skill_dir).as_posix()
        if any(part.startswith(".") for part in Path(rel_sub).parts):
            continue
        if not child.resolve().is_relative_to(resolved_root):
            raise AgentSyncError(f"Skill support file escapes skill directory: {child}")
        support_files[rel_sub] = child.read_bytes()

    return CanonicalSkill(
        name=name,
        body=body.replace(MANAGED_MARKER, "").strip(),
        description=description,
        targets=targets,
        support_files=support_files,
        source_path=rel_md,
    )


def load_canonical_sources(
    config: ProjectConfig,
    cwd: Path,
) -> tuple[list[CanonicalRule], list[CanonicalSkill]]:
    """Load and unify bundled SDD packs, Tier 3 packs, and standalone canonical files."""
    rules_by_name: dict[str, CanonicalRule] = {}
    skills_by_name: dict[str, CanonicalSkill] = {}

    # 1. Existing bundled + Tier 3 packs (backward-compatible input)
    for filename, raw_md in _desired_managed_rules(config, cwd=cwd).items():
        rule = _parse_legacy_rule_to_canonical(filename, raw_md)
        rules_by_name[rule.name] = rule

    for skill_name in config.agents.skills:
        raw_skill = render_skill(skill_name, config, cwd=cwd)
        meta, _ = _split_frontmatter(raw_skill)
        skills_by_name[skill_name] = CanonicalSkill(
            name=skill_name,
            body=_strip_frontmatter_and_marker(raw_skill),
            description=str(meta.get("description", "")).strip(),
            targets=["all"],
            support_files={},
            source_path=f"<pack>/{skill_name}/SKILL.md",
        )

    # 2. Standalone canonical files from agents.compiler.source_dir (overrides by name)
    source_root = cwd / config.agents.compiler.source_dir
    rules_dir = source_root / "rules"
    if rules_dir.is_dir():
        for rule_file in sorted(rules_dir.glob("*.md")):
            if rule_file.is_file() and not rule_file.name.startswith("."):
                rule = _load_standalone_rule(rule_file, cwd)
                rules_by_name[rule.name] = rule

    skills_dir = source_root / "skills"
    if skills_dir.is_dir():
        for entry in sorted(skills_dir.iterdir()):
            if entry.is_dir() and not entry.name.startswith(".") and (entry / "SKILL.md").is_file():
                skill = _load_standalone_skill(entry, cwd)
                skills_by_name[skill.name] = skill

    ordered_rules = sorted(rules_by_name.values(), key=lambda r: (r.priority, r.name))
    ordered_skills = sorted(skills_by_name.values(), key=lambda s: s.name)
    return ordered_rules, ordered_skills


def _scan_text_block(label: str, text: str) -> list[SecurityFinding]:
    """Run Layer 1 secret, hidden-Unicode, pipe-to-shell, and prompt-injection checks on text."""
    findings: list[SecurityFinding] = []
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
                        f"({', '.join(bad_chars)})."
                    ),
                    file=label,
                    line=lineno,
                    remediation="Remove invisible Unicode control characters from the canonical rule/skill.",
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
                        file=label,
                        line=lineno,
                        remediation=remediation,
                    )
                )
        for code, pattern, message in _PROMPT_INJECTION_PATTERNS:
            if pattern.search(line):
                findings.append(
                    SecurityFinding(
                        code=code,
                        category="ai-rules",
                        severity="high",
                        message=message,
                        file=label,
                        line=lineno,
                        remediation="Remove prompt-injection or exfiltration instructions before compiling.",
                    )
                )
        if _PIPE_TO_SHELL_RE.search(line):
            findings.append(
                SecurityFinding(
                    code="unsafe_pipe_to_shell",
                    category="ai-rules",
                    severity="medium",
                    message="Rule/skill contains a `curl|sh` or `wget|bash` shell pipe pattern.",
                    file=label,
                    line=lineno,
                    remediation="Pin an immutable release artifact instead of piping remote scripts to a shell.",
                )
            )
    return findings


def audit_canonical_sources(
    rules: list[CanonicalRule],
    skills: list[CanonicalSkill],
) -> list[SecurityFinding]:
    """Audit all canonical rules and skills (including text support files) prior to emission."""
    findings: list[SecurityFinding] = []
    for rule in rules:
        label = rule.source_path or f"rule:{rule.name}"
        findings.extend(_scan_text_block(label, rule.body))
    for skill in skills:
        label = skill.source_path or f"skill:{skill.name}"
        findings.extend(_scan_text_block(label, skill.body))
        for rel_sub, raw_bytes in sorted(skill.support_files.items()):
            try:
                decoded = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                continue
            findings.extend(_scan_text_block(f"{label}:{rel_sub}", decoded))
    return findings


def _render_skill_markdown(skill: CanonicalSkill) -> str:
    fm: dict[str, Any] = {"name": skill.name}
    if skill.description:
        fm["description"] = skill.description
    fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
    return f"---\n{fm_yaml}\n---\n{MANAGED_MARKER}\n\n{skill.body.strip()}\n"


def _emit_skill_folder(base_dir: str, skill: CanonicalSkill) -> list[EmittedFile]:
    files = [
        EmittedFile(
            rel_path=f"{base_dir}/{skill.name}/SKILL.md",
            text=_render_skill_markdown(skill),
        )
    ]
    for rel_sub, raw_bytes in sorted(skill.support_files.items()):
        files.append(
            EmittedFile(
                rel_path=f"{base_dir}/{skill.name}/{rel_sub}",
                raw_bytes=raw_bytes,
            )
        )
    return files


def _render_always_block(
    *,
    heading: str,
    rules: list[CanonicalRule],
    scoped_rules: list[CanonicalRule] | None = None,
    skills: list[CanonicalSkill] | None = None,
    source_dir: str = ".spechatch/agents",
) -> str:
    lines: list[str] = [
        _MANAGED_START,
        MANAGED_MARKER,
        f"## {heading}",
        "",
    ]
    for rule in rules:
        lines.append(f"### `{rule.name}`")
        if rule.description:
            lines.append(f"*{rule.description}*")
        lines.append("")
        lines.append(rule.body.strip())
        lines.append("")

    if scoped_rules:
        lines.append("### Scoped Rules Index")
        lines.append("")
        lines.append("| Rule | Scope | Applies To / Trigger | Canonical Source |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for rule in scoped_rules:
            trigger_info = ", ".join(rule.globs) if rule.globs else (rule.description or rule.scope)
            src = rule.source_path or f"{source_dir}/rules/{rule.name}.md"
            lines.append(f"| `{rule.name}` | `{rule.scope}` | {trigger_info} | `{src}` |")
        lines.append("")

    if skills:
        lines.append("### Skills")
        lines.append("")
        for skill in skills:
            src = skill.source_path or f"{source_dir}/skills/{skill.name}/SKILL.md"
            desc = f" — {skill.description}" if skill.description else ""
            extras = ""
            if skill.support_files:
                extra_list = ", ".join(sorted(skill.support_files.keys()))
                extras = f" (helpers: `{extra_list}`)"
            lines.append(f"- **`{skill.name}`** (`{src}`){desc}{extras}")
        lines.append("")

    lines.append(_MANAGED_END)
    return "\n".join(lines).rstrip() + "\n"


def _merge_managed_section(existing: str | None, managed_block: str, *, header: str) -> str:
    """Replace only the `<!-- spechatch:start --> ... <!-- spechatch:end -->` region, preserving user prose."""
    if not existing:
        return f"# {header}\n\n{managed_block}"
    normalized = existing.replace("\r\n", "\n")
    start_idx = normalized.find(_MANAGED_START)
    end_idx = normalized.find(_MANAGED_END)
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        before = normalized[:start_idx]
        after = normalized[end_idx + len(_MANAGED_END) :]
        if after.startswith("\n"):
            after = after[1:]
        merged = before + managed_block + after
        return merged if merged.endswith("\n") else merged + "\n"
    sep = "\n\n" if not normalized.endswith("\n\n") else ""
    if normalized.endswith("\n") and sep == "\n\n":
        sep = "\n"
    return normalized + sep + managed_block


class TargetAdapter(abc.ABC):
    """Pure adapter that compiles canonical rules & skills into one IDE's native files."""

    target_name: str
    gitignore_patterns: tuple[str, ...] = ()

    @abc.abstractmethod
    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        """Return deterministic `EmittedFile` list for this IDE target."""


def _render_skills_index_rule(
    skills: list[CanonicalSkill],
    *,
    source_dir: str,
    frontmatter: dict[str, Any] | None = None,
) -> str:
    lines: list[str] = [MANAGED_MARKER, "", "# Skills Index", ""]
    for skill in skills:
        src = skill.source_path or f"{source_dir}/skills/{skill.name}/SKILL.md"
        desc = f" — {skill.description}" if skill.description else ""
        extras = ""
        if skill.support_files:
            extras = f" (helpers: `{', '.join(sorted(skill.support_files.keys()))}`)"
        lines.append(f"- **`{skill.name}`** (`{src}`){desc}{extras}")
    body = "\n".join(lines).rstrip() + "\n"
    if frontmatter:
        fm_yaml = yaml.safe_dump(frontmatter, sort_keys=False, default_flow_style=False).strip()
        return f"---\n{fm_yaml}\n---\n{body}"
    return body


class AntigravityAdapter(TargetAdapter):
    target_name = "antigravity"
    gitignore_patterns = (".agents/rules/", ".agents/skills/")

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        emitted: list[EmittedFile] = []
        for rule in rules:
            fm: dict[str, Any] = {"trigger": _SCOPE_TO_TRIGGER[rule.scope]}
            if rule.globs:
                fm["globs"] = ", ".join(rule.globs)
            if rule.description:
                fm["description"] = rule.description
            fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
            content = f"---\n{fm_yaml}\n---\n{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            emitted.append(EmittedFile(rel_path=f".agents/rules/{rule.name}.md", text=content))
        for skill in skills:
            emitted.extend(_emit_skill_folder(".agents/skills", skill))
        return emitted


class CursorAdapter(TargetAdapter):
    target_name = "cursor"
    gitignore_patterns = (".cursor/rules/", ".cursor/skills/")

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        emitted: list[EmittedFile] = []
        for rule in rules:
            fm: dict[str, Any] = {"alwaysApply": rule.scope == "always"}
            if rule.description:
                fm["description"] = rule.description
            if rule.globs:
                fm["globs"] = ", ".join(rule.globs)
            fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
            content = f"---\n{fm_yaml}\n---\n{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            emitted.append(EmittedFile(rel_path=f".cursor/rules/{rule.name}.mdc", text=content))
        for skill in skills:
            emitted.extend(_emit_skill_folder(".cursor/skills", skill))
        return emitted


class ClaudeAdapter(TargetAdapter):
    target_name = "claude"
    gitignore_patterns = ("CLAUDE.md", ".claude/rules/", ".claude/skills/")

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        emitted: list[EmittedFile] = []
        always_rules = [r for r in rules if r.scope == "always"]
        scoped_rules = [r for r in rules if r.scope != "always"]

        if always_rules:
            block = _render_always_block(
                heading=f"spechatch Rules ({config.project})",
                rules=always_rules,
                source_dir=config.agents.compiler.source_dir,
            )
            emitted.append(EmittedFile(rel_path="CLAUDE.md", managed_section=block))

        for rule in scoped_rules:
            fm: dict[str, Any] = {}
            if rule.globs:
                fm["paths"] = list(rule.globs)
            if rule.description:
                fm["description"] = rule.description
            if fm:
                fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
                content = f"---\n{fm_yaml}\n---\n{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            else:
                content = f"{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            emitted.append(EmittedFile(rel_path=f".claude/rules/{rule.name}.md", text=content))

        for skill in skills:
            emitted.extend(_emit_skill_folder(".claude/skills", skill))
        return emitted


class CodexAdapter(TargetAdapter):
    target_name = "codex"
    gitignore_patterns = ("AGENTS.md",)

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        always_rules = [r for r in rules if r.scope == "always"]
        scoped_rules = [r for r in rules if r.scope != "always"]
        if not always_rules and not scoped_rules and not skills:
            return []
        block = _render_always_block(
            heading=f"spechatch Instructions ({config.project})",
            rules=always_rules,
            scoped_rules=scoped_rules,
            skills=skills,
            source_dir=config.agents.compiler.source_dir,
        )
        return [EmittedFile(rel_path="AGENTS.md", managed_section=block)]


class CopilotAdapter(TargetAdapter):
    target_name = "copilot"
    gitignore_patterns = (
        ".github/copilot-instructions.md",
        ".github/instructions/",
        ".github/skills/",
    )

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        emitted: list[EmittedFile] = []
        always_rules = [r for r in rules if r.scope == "always"]
        scoped_rules = [r for r in rules if r.scope != "always"]

        if always_rules:
            block = _render_always_block(
                heading=f"spechatch Rules ({config.project})",
                rules=always_rules,
                source_dir=config.agents.compiler.source_dir,
            )
            emitted.append(
                EmittedFile(rel_path=".github/copilot-instructions.md", managed_section=block)
            )

        for rule in scoped_rules:
            fm: dict[str, Any] = {}
            if rule.globs:
                fm["applyTo"] = ", ".join(rule.globs)
            else:
                fm["applyTo"] = "**"
            if rule.description:
                fm["description"] = rule.description
            fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
            content = f"---\n{fm_yaml}\n---\n{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            emitted.append(
                EmittedFile(
                    rel_path=f".github/instructions/{rule.name}.instructions.md",
                    text=content,
                )
            )

        for skill in skills:
            emitted.extend(_emit_skill_folder(".github/skills", skill))
        return emitted


class WindsurfAdapter(TargetAdapter):
    target_name = "windsurf"
    gitignore_patterns = (".windsurf/rules/",)

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        emitted: list[EmittedFile] = []
        for rule in rules:
            fm: dict[str, Any] = {"trigger": _SCOPE_TO_TRIGGER[rule.scope]}
            if rule.globs:
                fm["globs"] = ", ".join(rule.globs)
            if rule.description:
                fm["description"] = rule.description
            fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
            content = f"---\n{fm_yaml}\n---\n{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            emitted.append(EmittedFile(rel_path=f".windsurf/rules/{rule.name}.md", text=content))
        if skills:
            emitted.append(
                EmittedFile(
                    rel_path=".windsurf/rules/spechatch-skills-index.md",
                    text=_render_skills_index_rule(
                        skills,
                        source_dir=config.agents.compiler.source_dir,
                        frontmatter={"trigger": "always_on"},
                    ),
                )
            )
        return emitted


class ClineAdapter(TargetAdapter):
    target_name = "cline"
    gitignore_patterns = (".clinerules/",)

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        emitted: list[EmittedFile] = []
        for rule in rules:
            fm: dict[str, Any] = {}
            if rule.globs:
                fm["paths"] = list(rule.globs)
            if rule.description:
                fm["description"] = rule.description
            if fm:
                fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
                content = f"---\n{fm_yaml}\n---\n{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            else:
                content = f"{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            emitted.append(EmittedFile(rel_path=f".clinerules/{rule.name}.md", text=content))
        if skills:
            emitted.append(
                EmittedFile(
                    rel_path=".clinerules/spechatch-skills-index.md",
                    text=_render_skills_index_rule(
                        skills,
                        source_dir=config.agents.compiler.source_dir,
                    ),
                )
            )
        return emitted


class RooAdapter(TargetAdapter):
    target_name = "roo"
    gitignore_patterns = (".roo/rules/",)

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        emitted: list[EmittedFile] = []
        for rule in rules:
            header_lines: list[str] = [MANAGED_MARKER, ""]
            if rule.description:
                header_lines.append(f"> {rule.description}")
            if rule.globs:
                header_lines.append(f"> Applies to: `{', '.join(rule.globs)}`")
            if rule.description or rule.globs:
                header_lines.append("")
            header_lines.append(rule.body.strip())
            content = "\n".join(header_lines).rstrip() + "\n"
            emitted.append(EmittedFile(rel_path=f".roo/rules/{rule.name}.md", text=content))
        if skills:
            emitted.append(
                EmittedFile(
                    rel_path=".roo/rules/spechatch-skills-index.md",
                    text=_render_skills_index_rule(
                        skills,
                        source_dir=config.agents.compiler.source_dir,
                    ),
                )
            )
        return emitted


class ContinueAdapter(TargetAdapter):
    target_name = "continue"
    gitignore_patterns = (".continue/rules/",)

    def compile(
        self,
        rules: list[CanonicalRule],
        skills: list[CanonicalSkill],
        *,
        config: ProjectConfig,
    ) -> list[EmittedFile]:
        emitted: list[EmittedFile] = []
        for rule in rules:
            fm: dict[str, Any] = {"alwaysApply": rule.scope == "always"}
            if rule.description:
                fm["description"] = rule.description
            if rule.globs:
                fm["globs"] = ", ".join(rule.globs)
            fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
            content = f"---\n{fm_yaml}\n---\n{MANAGED_MARKER}\n\n{rule.body.strip()}\n"
            emitted.append(EmittedFile(rel_path=f".continue/rules/{rule.name}.md", text=content))
        if skills:
            emitted.append(
                EmittedFile(
                    rel_path=".continue/rules/spechatch-skills-index.md",
                    text=_render_skills_index_rule(
                        skills,
                        source_dir=config.agents.compiler.source_dir,
                        frontmatter={"alwaysApply": True},
                    ),
                )
            )
        return emitted


ADAPTER_REGISTRY: dict[str, TargetAdapter] = {
    "antigravity": AntigravityAdapter(),
    "cursor": CursorAdapter(),
    "claude": ClaudeAdapter(),
    "codex": CodexAdapter(),
    "copilot": CopilotAdapter(),
    "windsurf": WindsurfAdapter(),
    "cline": ClineAdapter(),
    "roo": RooAdapter(),
    "continue": ContinueAdapter(),
}


def resolve_compiler_targets(
    config: ProjectConfig,
    cwd: Path,
    *,
    cli_targets: list[str] | None = None,
    global_env: Path | None = None,
) -> list[str]:
    """Resolve active compiler targets honoring `gitignore_targets` + `SPECHATCH_AGENT_TARGETS`."""
    if cli_targets:
        raw_targets = cli_targets
    elif config.agents.compiler.gitignore_targets:
        settings = load_settings(
            cwd=cwd,
            global_env=global_env,
            secret_prefix=config.secret_prefix,
        )
        if settings.agent_targets and settings.agent_targets.strip():
            raw_targets = [t.strip() for t in settings.agent_targets.split(",") if t.strip()]
        else:
            raw_targets = list(config.agents.targets)
    else:
        raw_targets = list(config.agents.targets)

    cleaned = [t.strip().lower() for t in raw_targets if t.strip()]
    unknown = [t for t in cleaned if t not in ADAPTER_REGISTRY]
    if unknown:
        valid = ", ".join(sorted(ADAPTER_REGISTRY.keys()))
        raise AgentSyncError(
            f"Unknown compiler target(s): {', '.join(unknown)}. Valid targets: {valid}."
        )
    return cleaned


_GITIGNORE_START = "# spechatch-agent-targets:start"
_GITIGNORE_END = "# spechatch-agent-targets:end"


def _ensure_gitignore_patterns(cwd: Path, patterns: list[str]) -> None:
    """Idempotently ensure managed IDE target patterns are listed in `.gitignore`."""
    if not patterns:
        return
    gi_path = cwd / ".gitignore"
    existing = gi_path.read_text(encoding="utf-8") if gi_path.is_file() else ""
    normalized = existing.replace("\r\n", "\n")
    block_lines = [_GITIGNORE_START, *sorted(dict.fromkeys(patterns)), _GITIGNORE_END]
    block = "\n".join(block_lines) + "\n"

    start_idx = normalized.find(_GITIGNORE_START)
    end_idx = normalized.find(_GITIGNORE_END)
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        before = normalized[:start_idx]
        after = normalized[end_idx + len(_GITIGNORE_END) :]
        if after.startswith("\n"):
            after = after[1:]
        updated = before + block + after
    elif normalized:
        sep = "\n" if normalized.endswith("\n") else "\n\n"
        updated = normalized + sep + block
    else:
        updated = block

    if updated != normalized:
        gi_path.write_text(updated, encoding="utf-8", newline="\n")


def _write_binary_file(
    path: Path,
    payload: bytes,
    *,
    dry_run: bool,
) -> SyncItemResult:
    if path.exists():
        if path.read_bytes() == payload:
            return SyncItemResult(path=path, action="unchanged")
        if not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        return SyncItemResult(path=path, action="update")
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    return SyncItemResult(path=path, action="create")


def _write_managed_section_file(
    path: Path,
    managed_block: str,
    *,
    header: str,
    dry_run: bool,
    diff: bool,
) -> SyncItemResult:
    existing = path.read_text(encoding="utf-8") if path.is_file() else None
    merged = _merge_managed_section(existing, managed_block, header=header)
    if existing is not None:
        if existing.replace("\r\n", "\n") == merged:
            return SyncItemResult(path=path, action="unchanged")
        diff_text = _compute_diff(existing, merged, path) if diff else None
        if not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(merged, encoding="utf-8", newline="\n")
        return SyncItemResult(path=path, action="update", diff=diff_text)
    diff_text = _compute_diff("", merged, path) if diff else None
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(merged, encoding="utf-8", newline="\n")
    return SyncItemResult(path=path, action="create", diff=diff_text)


def compile_and_sync_agents(
    config: ProjectConfig,
    cwd: Path,
    *,
    targets: list[str] | None = None,
    dry_run: bool = False,
    diff: bool = False,
    force: bool = False,
    global_env: Path | None = None,
) -> SyncReport:
    """Compile canonical rules & skills across all active `TargetAdapter`s and sync to disk."""
    active_targets = resolve_compiler_targets(
        config,
        cwd,
        cli_targets=targets,
        global_env=global_env,
    )

    rules, skills = load_canonical_sources(config, cwd)

    if config.agents.compiler.security_gate:
        findings = audit_canonical_sources(rules, skills)
        blocking = [f for f in findings if f.severity in ("critical", "high")]
        if blocking:
            summary = "; ".join(
                f"[{f.severity.upper()}] {f.file}:{f.line} {f.code}" for f in blocking
            )
            raise AgentSyncError(
                f"Security gate blocked agent compilation ({len(blocking)} blocking finding(s)): {summary}"
            )

    report = SyncReport()
    gitignore_patterns: list[str] = []
    for target_name in active_targets:
        adapter = ADAPTER_REGISTRY[target_name]
        gitignore_patterns.extend(adapter.gitignore_patterns)
        t_rules = [r for r in rules if r.applies_to(target_name)]
        t_skills = [s for s in skills if s.applies_to(target_name)]
        emitted_files = adapter.compile(t_rules, t_skills, config=config)

        for emitted in emitted_files:
            dest = cwd / emitted.rel_path
            if emitted.managed_section is not None:
                res = _write_managed_section_file(
                    dest,
                    emitted.managed_section,
                    header=f"{config.project} — Agent Instructions",
                    dry_run=dry_run,
                    diff=diff,
                )
            elif emitted.raw_bytes is not None:
                res = _write_binary_file(dest, emitted.raw_bytes, dry_run=dry_run)
            elif emitted.text is not None:
                res = _write_managed_file(
                    dest,
                    emitted.text,
                    dry_run=dry_run,
                    force=force,
                    show_diff=diff,
                )
            else:
                continue
            report.items.append(res)

    if config.agents.compiler.gitignore_targets and not dry_run:
        _ensure_gitignore_patterns(cwd, gitignore_patterns)

    return report


def check_agent_compiler_drift(
    config: ProjectConfig,
    cwd: Path,
    *,
    targets: list[str] | None = None,
    global_env: Path | None = None,
) -> list[str]:
    """Return relative paths of compiled target files that are missing or drifted from canonical sources."""
    if not config.agents.compiler.enabled:
        return []
    report = compile_and_sync_agents(
        config,
        cwd,
        targets=targets,
        dry_run=True,
        diff=False,
        force=False,
        global_env=global_env,
    )
    drifted: list[str] = []
    for item in report.items:
        if item.action != "unchanged":
            try:
                rel = item.path.relative_to(cwd).as_posix()
            except ValueError:
                rel = item.path.as_posix()
            drifted.append(rel)
    return sorted(drifted)


# ---------------------------------------------------------------------------
# Phase C (000062): Brownfield Rule & Skill Importer
# ---------------------------------------------------------------------------

ImportAction = Literal[
    "imported", "overwritten", "deduplicated", "skipped_managed", "skipped_existing"
]

IMPORT_SOURCES: tuple[str, ...] = (
    "antigravity",
    "cursor",
    "claude",
    "copilot",
    "windsurf",
    "cline",
    "roo",
    "continue",
)


class ImportItemResult(BaseModel):
    """Single item outcome recorded by `import_agent_sources`."""

    kind: Literal["rule", "skill"]
    name: str
    source_path: str
    dest_path: str
    action: ImportAction


class ImportReport(BaseModel):
    """Summary returned by `import_agent_sources`."""

    source_dir: str
    dry_run: bool = False
    items: list[ImportItemResult] = Field(default_factory=list)


def _slugify_canonical_name(raw: str) -> str:
    """Normalize an arbitrary brownfield filename into a safe canonical name."""
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", raw.strip().lower()).strip("-_")
    if not cleaned or not cleaned[0].isalnum():
        cleaned = f"rule-{cleaned}" if cleaned else "imported-rule"
    return cleaned


def _strip_managed_sections(text: str) -> str:
    """Remove `<!-- spechatch:start --> ... <!-- spechatch:end -->` blocks from shared root files."""
    normalized = text.replace("\r\n", "\n")
    while True:
        start_idx = normalized.find(_MANAGED_START)
        end_idx = normalized.find(_MANAGED_END)
        if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
            break
        before = normalized[:start_idx]
        after = normalized[end_idx + len(_MANAGED_END) :]
        normalized = before + after
    return normalized.strip()


def _body_hash(body: str) -> str:
    collapsed = "\n".join(line.rstrip() for line in body.replace("\r\n", "\n").strip().splitlines())
    return hashlib.sha256(collapsed.encode("utf-8")).hexdigest()


def _render_canonical_rule_markdown(rule: CanonicalRule) -> str:
    fm: dict[str, Any] = {
        "name": rule.name,
        "kind": "rule",
        "scope": rule.scope,
    }
    if rule.globs:
        fm["globs"] = list(rule.globs)
    if rule.description:
        fm["description"] = rule.description
    if rule.targets and rule.targets != ["all"]:
        fm["targets"] = list(rule.targets)
    if rule.priority != 50:
        fm["priority"] = rule.priority
    fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
    return f"---\n{fm_yaml}\n---\n\n{rule.body.strip()}\n"


def _render_canonical_skill_markdown(skill: CanonicalSkill) -> str:
    fm: dict[str, Any] = {"name": skill.name}
    if skill.description:
        fm["description"] = skill.description
    if skill.targets and skill.targets != ["all"]:
        fm["targets"] = list(skill.targets)
    fm_yaml = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False).strip()
    return f"---\n{fm_yaml}\n---\n\n{skill.body.strip()}\n"


def _collect_skill_folder_for_import(
    skill_dir: Path,
    cwd: Path,
) -> tuple[CanonicalSkill | None, bool]:
    """Return `(skill, is_managed)` for a brownfield skill folder."""
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return None, False
    raw = skill_md.read_text(encoding="utf-8")
    if MANAGED_MARKER in raw:
        return None, True
    meta, body = _split_frontmatter(raw)
    name = _slugify_canonical_name(str(meta.get("name") or skill_dir.name))
    description = str(meta.get("description", "")).strip()
    support_files: dict[str, bytes] = {}
    resolved_root = skill_dir.resolve()
    for child in sorted(skill_dir.rglob("*")):
        if child.is_dir() or child.is_symlink():
            continue
        if child.name == "SKILL.md" and child.parent == skill_dir:
            continue
        rel_sub = child.relative_to(skill_dir).as_posix()
        if any(part.startswith(".") for part in Path(rel_sub).parts):
            continue
        if not child.resolve().is_relative_to(resolved_root):
            continue
        support_files[rel_sub] = child.read_bytes()
    return (
        CanonicalSkill(
            name=name,
            body=body.strip(),
            description=description,
            support_files=support_files,
            source_path=skill_md.relative_to(cwd).as_posix(),
        ),
        False,
    )


def _discover_ide_rules_and_skills(
    ide: str,
    cwd: Path,
) -> tuple[
    list[CanonicalRule], list[CanonicalSkill], list[tuple[Literal["rule", "skill"], str, str]]
]:
    """Discover unmanaged rules/skills from a single IDE layout.

    Returns `(rules, skills, skipped_managed_list)` where each skipped entry is `(kind, name, rel_path)`.
    """
    rules: list[CanonicalRule] = []
    skills: list[CanonicalSkill] = []
    skipped_managed: list[tuple[Literal["rule", "skill"], str, str]] = []

    def _scan_rule_dir(
        directory: Path,
        pattern: str,
        *,
        strip_suffix: str = "",
        mode: str = "trigger",
    ) -> None:
        if not directory.is_dir():
            return
        for fpath in sorted(directory.glob(pattern)):
            if not fpath.is_file() or fpath.name.startswith("."):
                continue
            rel = fpath.relative_to(cwd).as_posix()
            raw = fpath.read_text(encoding="utf-8")
            stem = fpath.name
            if strip_suffix and stem.endswith(strip_suffix):
                stem = stem[: -len(strip_suffix)]
            else:
                stem = fpath.stem
            name = _slugify_canonical_name(stem)
            if MANAGED_MARKER in raw:
                skipped_managed.append(("rule", name, rel))
                continue
            meta, body = _split_frontmatter(raw)
            if not body.strip():
                continue
            globs: list[str] = []
            scope: CanonicalScope = "always"
            description = str(meta.get("description", "")).strip()

            if mode == "trigger":
                raw_trig = str(meta.get("trigger", "always_on")).strip().lower()
                scope = _TRIGGER_TO_SCOPE.get(raw_trig, "always")
                globs = _normalize_globs(meta.get("globs"))
                if scope == "glob" and not globs:
                    scope = "always"
            elif mode == "cursor":
                always_apply = meta.get("alwaysApply")
                globs = _normalize_globs(meta.get("globs"))
                if always_apply is True:
                    scope = "always"
                elif globs:
                    scope = "glob"
                elif description:
                    scope = "model"
                else:
                    scope = "manual"
            elif mode == "claude":
                globs = _normalize_globs(meta.get("paths") or meta.get("globs"))
                if globs:
                    scope = "glob"
                elif description:
                    scope = "model"
                else:
                    scope = "always"
            elif mode == "copilot":
                raw_apply = _normalize_globs(meta.get("applyTo"))
                globs = [g for g in raw_apply if g != "**"]
                if globs:
                    scope = "glob"
                elif description:
                    scope = "model"
                else:
                    scope = "always"
            else:
                scope = "always"

            rules.append(
                CanonicalRule(
                    name=name,
                    body=body.strip(),
                    scope=scope,
                    globs=globs,
                    description=description,
                    source_path=rel,
                )
            )

    def _scan_skills_dir(directory: Path) -> None:
        if not directory.is_dir():
            return
        for entry in sorted(directory.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            skill, is_managed = _collect_skill_folder_for_import(entry, cwd)
            if is_managed:
                skipped_managed.append(
                    (
                        "skill",
                        _slugify_canonical_name(entry.name),
                        (entry / "SKILL.md").relative_to(cwd).as_posix(),
                    )
                )
            elif skill is not None:
                skills.append(skill)

    def _scan_root_instructions(fpath: Path, canonical_name: str, desc: str) -> None:
        if not fpath.is_file():
            return
        rel = fpath.relative_to(cwd).as_posix()
        raw = fpath.read_text(encoding="utf-8")
        unmanaged = _strip_managed_sections(raw)
        if not unmanaged:
            if MANAGED_MARKER in raw:
                skipped_managed.append(("rule", canonical_name, rel))
            return
        rules.append(
            CanonicalRule(
                name=canonical_name,
                body=unmanaged,
                scope="always",
                description=desc,
                source_path=rel,
            )
        )

    if ide == "antigravity":
        _scan_rule_dir(cwd / ".agents" / "rules", "*.md", mode="trigger")
        _scan_skills_dir(cwd / ".agents" / "skills")
    elif ide == "cursor":
        _scan_rule_dir(cwd / ".cursor" / "rules", "*.mdc", mode="cursor")
        _scan_skills_dir(cwd / ".cursor" / "skills")
    elif ide == "claude":
        _scan_root_instructions(cwd / "CLAUDE.md", "claude-instructions", "Imported from CLAUDE.md")
        _scan_rule_dir(cwd / ".claude" / "rules", "*.md", mode="claude")
        _scan_skills_dir(cwd / ".claude" / "skills")
    elif ide == "copilot":
        _scan_root_instructions(
            cwd / ".github" / "copilot-instructions.md",
            "copilot-instructions",
            "Imported from .github/copilot-instructions.md",
        )
        _scan_rule_dir(
            cwd / ".github" / "instructions",
            "*.instructions.md",
            strip_suffix=".instructions.md",
            mode="copilot",
        )
        _scan_skills_dir(cwd / ".github" / "skills")
    elif ide == "windsurf":
        _scan_rule_dir(cwd / ".windsurf" / "rules", "*.md", mode="trigger")
    elif ide == "cline":
        _scan_rule_dir(cwd / ".clinerules", "*.md", mode="claude")
    elif ide == "roo":
        _scan_rule_dir(cwd / ".roo" / "rules", "*.md", mode="plain")
    elif ide == "continue":
        _scan_rule_dir(cwd / ".continue" / "rules", "*.md", mode="cursor")

    return rules, skills, skipped_managed


def import_agent_sources(
    config: ProjectConfig,
    cwd: Path,
    *,
    source: str = "auto",
    dry_run: bool = False,
    force: bool = False,
) -> ImportReport:
    """Import brownfield IDE rules & skills into `agents.compiler.source_dir`."""
    src_norm = source.strip().lower()
    if src_norm == "auto":
        ide_list = list(IMPORT_SOURCES)
    elif src_norm in IMPORT_SOURCES:
        ide_list = [src_norm]
    else:
        valid = ", ".join(("auto", *IMPORT_SOURCES))
        raise AgentSyncError(f"Unknown import source '{source}'. Valid sources: {valid}.")

    source_dir_rel = config.agents.compiler.source_dir.rstrip("/")
    source_root = cwd / source_dir_rel
    report = ImportReport(source_dir=source_dir_rel, dry_run=dry_run)

    discovered_rules: list[CanonicalRule] = []
    discovered_skills: list[CanonicalSkill] = []
    seen_rule_names: set[str] = set()
    seen_rule_hashes: set[str] = set()
    seen_skill_names: set[str] = set()

    for ide in ide_list:
        ide_rules, ide_skills, skipped_managed = _discover_ide_rules_and_skills(ide, cwd)
        for kind, name, rel_src in skipped_managed:
            dest_rel = (
                f"{source_dir_rel}/rules/{name}.md"
                if kind == "rule"
                else f"{source_dir_rel}/skills/{name}/SKILL.md"
            )
            report.items.append(
                ImportItemResult(
                    kind=kind,
                    name=name,
                    source_path=rel_src,
                    dest_path=dest_rel,
                    action="skipped_managed",
                )
            )

        for rule in ide_rules:
            dest_rel = f"{source_dir_rel}/rules/{rule.name}.md"
            h = _body_hash(rule.body)
            if rule.name in seen_rule_names or h in seen_rule_hashes:
                report.items.append(
                    ImportItemResult(
                        kind="rule",
                        name=rule.name,
                        source_path=rule.source_path,
                        dest_path=dest_rel,
                        action="deduplicated",
                    )
                )
                continue
            seen_rule_names.add(rule.name)
            seen_rule_hashes.add(h)
            discovered_rules.append(rule)

        for skill in ide_skills:
            dest_rel = f"{source_dir_rel}/skills/{skill.name}/SKILL.md"
            if skill.name in seen_skill_names:
                report.items.append(
                    ImportItemResult(
                        kind="skill",
                        name=skill.name,
                        source_path=skill.source_path,
                        dest_path=dest_rel,
                        action="deduplicated",
                    )
                )
                continue
            seen_skill_names.add(skill.name)
            discovered_skills.append(skill)

    # Layer 1 security gate before writing anything to source_dir
    if config.agents.compiler.security_gate and (discovered_rules or discovered_skills):
        findings = audit_canonical_sources(discovered_rules, discovered_skills)
        blocking = [f for f in findings if f.severity in ("critical", "high")]
        if blocking:
            summary = "; ".join(
                f"[{f.severity.upper()}] {f.file}:{f.line} {f.code}" for f in blocking
            )
            raise AgentSyncError(
                f"Security gate blocked agent import ({len(blocking)} blocking finding(s)): {summary}"
            )

    for rule in discovered_rules:
        dest_rel = f"{source_dir_rel}/rules/{rule.name}.md"
        dest_path = source_root / "rules" / f"{rule.name}.md"
        existed = dest_path.is_file()
        if existed and not force:
            report.items.append(
                ImportItemResult(
                    kind="rule",
                    name=rule.name,
                    source_path=rule.source_path,
                    dest_path=dest_rel,
                    action="skipped_existing",
                )
            )
            continue
        rendered = _render_canonical_rule_markdown(rule)
        if not dry_run:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            dest_path.write_text(rendered, encoding="utf-8", newline="\n")
        report.items.append(
            ImportItemResult(
                kind="rule",
                name=rule.name,
                source_path=rule.source_path,
                dest_path=dest_rel,
                action="overwritten" if existed else "imported",
            )
        )

    for skill in discovered_skills:
        dest_rel = f"{source_dir_rel}/skills/{skill.name}/SKILL.md"
        dest_dir = source_root / "skills" / skill.name
        dest_md = dest_dir / "SKILL.md"
        existed = dest_md.is_file()
        if existed and not force:
            report.items.append(
                ImportItemResult(
                    kind="skill",
                    name=skill.name,
                    source_path=skill.source_path,
                    dest_path=dest_rel,
                    action="skipped_existing",
                )
            )
            continue
        if not dry_run:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_md.write_text(
                _render_canonical_skill_markdown(skill), encoding="utf-8", newline="\n"
            )
            for rel_sub, raw_bytes in sorted(skill.support_files.items()):
                sub_dest = dest_dir / rel_sub
                sub_dest.parent.mkdir(parents=True, exist_ok=True)
                sub_dest.write_bytes(raw_bytes)
        report.items.append(
            ImportItemResult(
                kind="skill",
                name=skill.name,
                source_path=skill.source_path,
                dest_path=dest_rel,
                action="overwritten" if existed else "imported",
            )
        )

    return report


# ---------------------------------------------------------------------------
# Phase D (000063): Incubator Org Pack Registry Packaging & Local Install
# ---------------------------------------------------------------------------


def compute_pack_sha256(files: dict[str, str]) -> str:
    """Compute a deterministic SHA-256 hex digest over sorted `(rel_path, content)` pairs."""
    h = hashlib.sha256()
    for rel_path in sorted(files.keys()):
        h.update(rel_path.encode("utf-8"))
        h.update(b"\x00")
        h.update(files[rel_path].replace("\r\n", "\n").encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def _validate_safe_rel_path(rel_path: str) -> str:
    cleaned = rel_path.strip()
    if not cleaned or cleaned.startswith("/") or "\\" in cleaned or ":" in cleaned.split("/", 1)[0]:
        raise AgentSyncError(f"Unsafe relative file path in org pack: '{rel_path}'.")
    parts = PurePosixPath(cleaned).parts
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise AgentSyncError(f"Unsafe relative file path in org pack: '{rel_path}'.")
    return "/".join(parts)


def collect_pack_files_for_push(
    pack_dir: Path,
    *,
    security_gate: bool = True,
) -> dict[str, str]:
    """Collect UTF-8 files from `pack_dir` for publishing to the Incubator Org Pack Registry."""
    if not pack_dir.is_dir():
        raise AgentSyncError(f"Pack directory not found: {pack_dir}")
    resolved_root = pack_dir.resolve()
    files: dict[str, str] = {}
    for child in sorted(pack_dir.rglob("*")):
        if child.is_dir() or child.is_symlink():
            continue
        rel = child.relative_to(pack_dir).as_posix()
        if any(part.startswith(".") for part in Path(rel).parts):
            continue
        if not child.resolve().is_relative_to(resolved_root):
            raise AgentSyncError(f"File escapes pack directory: {child}")
        try:
            text = child.read_text(encoding="utf-8").replace("\r\n", "\n")
        except UnicodeDecodeError as exc:
            raise AgentSyncError(
                f"Org packs only support UTF-8 text files; failed reading '{rel}'."
            ) from exc
        if security_gate:
            findings = _scan_text_block(rel, text)
            blocking = [f for f in findings if f.severity in ("critical", "high")]
            if blocking:
                summary = "; ".join(
                    f"[{f.severity.upper()}] {f.file}:{f.line} {f.code}" for f in blocking
                )
                raise AgentSyncError(
                    f"Security gate blocked org pack push ({len(blocking)} finding(s)): {summary}"
                )
        files[rel] = text

    if not files:
        raise AgentSyncError(f"No publishable text files found in pack directory: {pack_dir}")
    return files


def install_org_pack_locally(
    pack_payload: dict[str, Any],
    cwd: Path,
    *,
    dest_dir: Path | None = None,
    security_gate: bool = True,
) -> tuple[Path, int]:
    """Verify checksum & security gate, write org pack files locally, and stamp provenance."""
    name = _validate_safe_name(str(pack_payload.get("name", "")), origin="org-pack")
    version = str(pack_payload.get("version", "")).strip()
    raw_files = pack_payload.get("files")
    if not isinstance(raw_files, dict) or not raw_files:
        raise AgentSyncError(f"Org pack '{name}' contains no files.")

    normalized_files: dict[str, str] = {}
    for raw_rel, content in sorted(raw_files.items()):
        safe_rel = _validate_safe_rel_path(str(raw_rel))
        norm_text = str(content).replace("\r\n", "\n")
        if security_gate:
            findings = _scan_text_block(f"{name}/{safe_rel}", norm_text)
            blocking = [f for f in findings if f.severity in ("critical", "high")]
            if blocking:
                summary = "; ".join(
                    f"[{f.severity.upper()}] {f.file}:{f.line} {f.code}" for f in blocking
                )
                raise AgentSyncError(
                    f"Security gate blocked org pack pull '{name}' ({len(blocking)} finding(s)): {summary}"
                )
        normalized_files[safe_rel] = norm_text

    expected_sha = str(pack_payload.get("content_sha256", "")).strip()
    actual_sha = compute_pack_sha256(normalized_files)
    if expected_sha and actual_sha != expected_sha:
        raise AgentSyncError(
            f"Checksum mismatch for org pack '{name}@{version}': expected {expected_sha}, got {actual_sha}."
        )

    target_root = dest_dir if dest_dir is not None else (cwd / ".spechatch" / "packs" / name)
    target_root.mkdir(parents=True, exist_ok=True)
    for rel, text in normalized_files.items():
        dest_file = target_root / rel
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        dest_file.write_text(text, encoding="utf-8", newline="\n")

    provenance = {
        "source": "incubator",
        "name": name,
        "version": version,
        "content_sha256": actual_sha,
        "published_by": pack_payload.get("published_by"),
    }
    (target_root / ".spechatch-source.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return target_root, len(normalized_files)
