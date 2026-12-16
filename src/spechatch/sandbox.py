"""Universal Agent Sandbox Policy Compiler (E-0007 / 000096).

Compiles the canonical `sandbox:` block in `spechatch.project.yml` into deterministic,
IDE-native sandbox and ignore files across pluggable `SandboxTargetAdapter` implementations
with zero runtime prompt-token overhead.
"""

from __future__ import annotations

import abc
import difflib
import json
import re
import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig, SandboxPolicyConfig, SandboxTarget

_AIIGNORE_START = "# spechatch:sandbox:start"
_AIIGNORE_END = "# spechatch:sandbox:end"

_TOML_SECTION_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")
_TOML_KEY_RE = re.compile(r"^\s*([A-Za-z0-9_-]+)\s*=")

SandboxFileAction = Literal[
    "create",
    "update",
    "unchanged",
    "would_create",
    "would_update",
]


class SandboxError(Exception):
    """Raised when sandbox compilation encounters invalid targets or malformed files."""


class SandboxTargetInfo(BaseModel):
    """Metadata describing a supported IDE sandbox compilation target."""

    target: SandboxTarget
    output_paths: list[str]
    supports_filesystem: bool
    supports_network_domains: bool
    supports_env_deny: bool
    notes: str


class CompiledSandboxFile(BaseModel):
    """Single compiled IDE sandbox or ignore file produced by an adapter."""

    target: SandboxTarget
    path: Path
    display_path: str
    action: SandboxFileAction
    content: str
    diff: str = ""
    warnings: list[str] = Field(default_factory=list)
    global_scope: bool = False


class SandboxCompileReport(BaseModel):
    """Aggregate report returned by `compile_sandbox_policies()`."""

    enabled: bool
    targets: list[SandboxTarget] = Field(default_factory=list)
    files: list[CompiledSandboxFile] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    drift_count: int = 0
    dry_run: bool = False


# ==============================================================================
# Non-Destructive File Merge Helpers
# ==============================================================================


def _unified_diff(old_text: str, new_text: str, label: str) -> str:
    if old_text == new_text:
        return ""
    lines = list(
        difflib.unified_diff(
            old_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=f"a/{label}",
            tofile=f"b/{label}",
        )
    )
    return "".join(lines)


def _load_existing_json_dict(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SandboxError(f"Failed to read '{path}': {exc}") from exc
    if not raw.strip():
        return {}
    try:
        parsed: Any = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SandboxError(f"Malformed JSON in '{path}': {exc}") from exc
    if not isinstance(parsed, dict):
        raise SandboxError(f"Expected a JSON object at root of '{path}'.")
    return parsed


def _dump_json(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2) + "\n"


def _toml_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _toml_str_list(values: list[str]) -> str:
    return "[" + ", ".join(_toml_quote(v) for v in values) + "]"


def _merge_codex_toml(
    existing_text: str,
    *,
    path: Path,
    sandbox_mode: str,
    network_access: bool,
    writable_roots: list[str],
) -> str:
    """Non-destructively update `sandbox_mode` and `[sandbox_workspace_write]` in TOML."""
    if existing_text.strip():
        try:
            tomllib.loads(existing_text)
        except tomllib.TOMLDecodeError as exc:
            raise SandboxError(f"Malformed TOML in '{path}': {exc}") from exc

    lines = existing_text.splitlines()

    # Split into top-level lines (before first [table]) and table blocks.
    top_lines: list[str] = []
    tables: list[tuple[str, list[str]]] = []
    current_table: str | None = None
    current_body: list[str] = []

    for line in lines:
        sec_match = _TOML_SECTION_RE.match(line)
        if sec_match:
            if current_table is not None:
                tables.append((current_table, current_body))
            current_table = sec_match.group(1).strip()
            current_body = [line]
        elif current_table is None:
            top_lines.append(line)
        else:
            current_body.append(line)
    if current_table is not None:
        tables.append((current_table, current_body))

    # Update or insert top-level `sandbox_mode`.
    mode_line = f"sandbox_mode = {_toml_quote(sandbox_mode)}"
    replaced_mode = False
    new_top: list[str] = []
    for line in top_lines:
        m = _TOML_KEY_RE.match(line)
        if m and m.group(1) == "sandbox_mode":
            if not replaced_mode:
                new_top.append(mode_line)
                replaced_mode = True
        else:
            new_top.append(line)
    if not replaced_mode:
        while new_top and not new_top[-1].strip():
            new_top.pop()
        new_top.append(mode_line)

    # Build/merge `[sandbox_workspace_write]` table.
    net_line = f"network_access = {'true' if network_access else 'false'}"
    roots_line = f"writable_roots = {_toml_str_list(writable_roots)}"
    managed_keys = {"network_access": net_line, "writable_roots": roots_line}

    found_table = False
    new_tables: list[tuple[str, list[str]]] = []
    for table_name, body in tables:
        if table_name != "sandbox_workspace_write":
            new_tables.append((table_name, body))
            continue
        found_table = True
        updated_body: list[str] = [body[0]]
        seen_keys: set[str] = set()
        for line in body[1:]:
            m = _TOML_KEY_RE.match(line)
            if m and m.group(1) in managed_keys:
                key = m.group(1)
                if key not in seen_keys:
                    updated_body.append(managed_keys[key])
                    seen_keys.add(key)
            else:
                updated_body.append(line)
        while len(updated_body) > 1 and not updated_body[-1].strip():
            updated_body.pop()
        for key in ("network_access", "writable_roots"):
            if key not in seen_keys:
                updated_body.append(managed_keys[key])
        new_tables.append((table_name, updated_body))

    if not found_table:
        new_tables.append(
            (
                "sandbox_workspace_write",
                [
                    "[sandbox_workspace_write]",
                    net_line,
                    roots_line,
                ],
            )
        )

    out_sections: list[str] = []
    top_block = "\n".join(new_top).strip("\n")
    if top_block:
        out_sections.append(top_block)
    for _, body in new_tables:
        out_sections.append("\n".join(body).strip("\n"))

    rendered = "\n\n".join(out_sections) + "\n"
    try:
        tomllib.loads(rendered)
    except tomllib.TOMLDecodeError as exc:
        raise SandboxError(f"Generated invalid TOML for '{path}': {exc}") from exc
    return rendered


def _merge_managed_block(
    existing_text: str,
    *,
    start_marker: str,
    end_marker: str,
    block_lines: list[str],
) -> str:
    """Replace or append a marker-delimited managed block without touching user lines."""
    managed = "\n".join([start_marker, *block_lines, end_marker])
    if start_marker in existing_text and end_marker in existing_text:
        before, _, rest = existing_text.partition(start_marker)
        _, _, after = rest.partition(end_marker)
        combined = before + managed + after
        return combined.rstrip("\n") + "\n"

    stripped = existing_text.rstrip("\n")
    if not stripped:
        return managed + "\n"
    return stripped + "\n\n" + managed + "\n"


def _normalize_repo_relative(pattern: str) -> str | None:
    cleaned = pattern.strip()
    if not cleaned:
        return None
    if cleaned.startswith("~") or cleaned.startswith("/"):
        return None
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned or None


# ==============================================================================
# Target Adapters
# ==============================================================================


class SandboxTargetAdapter(abc.ABC):
    """Base protocol for compiling a canonical `SandboxPolicyConfig` to an IDE target."""

    target: SandboxTarget

    @abc.abstractmethod
    def info(self) -> SandboxTargetInfo:
        """Return target metadata and capability matrix."""

    @abc.abstractmethod
    def compile(
        self,
        policy: SandboxPolicyConfig,
        cwd: Path,
        *,
        include_global: bool = False,
        home_dir: Path | None = None,
    ) -> list[tuple[Path, str, str, list[str], bool]]:
        """Return list of `(abs_path, display_path, content, warnings, global_scope)`."""


class ClaudeCodeSandboxAdapter(SandboxTargetAdapter):
    target: SandboxTarget = "claude-code"

    def info(self) -> SandboxTargetInfo:
        return SandboxTargetInfo(
            target=self.target,
            output_paths=[".claude/settings.json"],
            supports_filesystem=True,
            supports_network_domains=True,
            supports_env_deny=True,
            notes="Merges into the `sandbox` key of `.claude/settings.json` (Seatbelt / Bubblewrap).",
        )

    def compile(
        self,
        policy: SandboxPolicyConfig,
        cwd: Path,
        *,
        include_global: bool = False,
        home_dir: Path | None = None,
    ) -> list[tuple[Path, str, str, list[str], bool]]:
        del include_global, home_dir
        path = cwd / ".claude" / "settings.json"
        existing = _load_existing_json_dict(path)
        warnings: list[str] = []

        if policy.network.mode == "allowlist" and not policy.network.allowed_domains:
            warnings.append(
                "claude-code: sandbox.network.mode='allowlist' has empty allowed_domains; all outbound domains will be blocked."
            )

        network_obj: dict[str, Any]
        if policy.network.mode == "full":
            network_obj = {"allowedDomains": ["*"], "strictAllowlist": False}
        elif policy.network.mode == "allowlist":
            network_obj = {
                "allowedDomains": list(policy.network.allowed_domains),
                "strictAllowlist": True,
            }
        else:
            network_obj = {"allowedDomains": [], "strictAllowlist": True}

        sandbox_obj: dict[str, Any] = {
            "enabled": True,
            "failIfUnavailable": policy.fail_if_unavailable,
            "filesystem": {
                "allowRead": ["."],
                "denyRead": list(policy.deny_read),
                "allowWrite": list(policy.writable_paths) or ["."],
                "denyWrite": list(policy.deny_write),
            },
            "network": network_obj,
        }
        if policy.deny_env_vars:
            sandbox_obj["credentials"] = {"envVars": {"DENY": list(policy.deny_env_vars)}}

        merged = dict(existing)
        merged["sandbox"] = sandbox_obj
        return [(path, ".claude/settings.json", _dump_json(merged), warnings, False)]


class CursorSandboxAdapter(SandboxTargetAdapter):
    target: SandboxTarget = "cursor"

    def info(self) -> SandboxTargetInfo:
        return SandboxTargetInfo(
            target=self.target,
            output_paths=[".cursor/sandbox.json"],
            supports_filesystem=True,
            supports_network_domains=False,
            supports_env_deny=False,
            notes="Generates `.cursor/sandbox.json` (`type`, `additionalReadwritePaths`, `readBoundary`).",
        )

    def compile(
        self,
        policy: SandboxPolicyConfig,
        cwd: Path,
        *,
        include_global: bool = False,
        home_dir: Path | None = None,
    ) -> list[tuple[Path, str, str, list[str], bool]]:
        del include_global, home_dir
        path = cwd / ".cursor" / "sandbox.json"
        existing = _load_existing_json_dict(path)
        warnings: list[str] = []

        if policy.network.mode == "allowlist" or policy.network.allowed_domains:
            warnings.append(
                "cursor: `.cursor/sandbox.json` does not natively support domain-level network allowlists."
            )
        if policy.deny_env_vars:
            warnings.append(
                "cursor: `.cursor/sandbox.json` does not natively support env-var denylists."
            )

        extra_paths = [p for p in policy.writable_paths if p.strip() not in ("", ".")]
        merged = dict(existing)
        merged["type"] = "workspace_readwrite"
        if extra_paths:
            merged["additionalReadwritePaths"] = extra_paths
        else:
            merged.pop("additionalReadwritePaths", None)
        if policy.deny_read:
            merged["readBoundary"] = "workspace"

        return [(path, ".cursor/sandbox.json", _dump_json(merged), warnings, False)]


class CodexSandboxAdapter(SandboxTargetAdapter):
    target: SandboxTarget = "codex"

    def info(self) -> SandboxTargetInfo:
        return SandboxTargetInfo(
            target=self.target,
            output_paths=[".codex/config.toml"],
            supports_filesystem=True,
            supports_network_domains=False,
            supports_env_deny=False,
            notes="Non-destructively merges `sandbox_mode` and `[sandbox_workspace_write]` in `.codex/config.toml`.",
        )

    def compile(
        self,
        policy: SandboxPolicyConfig,
        cwd: Path,
        *,
        include_global: bool = False,
        home_dir: Path | None = None,
    ) -> list[tuple[Path, str, str, list[str], bool]]:
        del include_global, home_dir
        path = cwd / ".codex" / "config.toml"
        existing_text = path.read_text(encoding="utf-8") if path.exists() else ""
        warnings: list[str] = []

        if policy.network.mode == "allowlist":
            warnings.append(
                "codex: `.codex/config.toml` supports boolean `network_access` only (no per-domain allowlist); setting `network_access = false`."
            )
            network_access = False
        else:
            network_access = policy.network.mode == "full"

        if policy.deny_read:
            warnings.append(
                "codex: `.codex/config.toml` does not natively express `deny_read` globs."
            )
        if policy.deny_env_vars:
            warnings.append(
                "codex: `.codex/config.toml` does not natively support `deny_env_vars`."
            )

        writable_roots = [p for p in policy.writable_paths if p.strip()] or ["."]
        rendered = _merge_codex_toml(
            existing_text,
            path=path,
            sandbox_mode="workspace-write",
            network_access=network_access,
            writable_roots=writable_roots,
        )
        return [(path, ".codex/config.toml", rendered, warnings, False)]


class JetBrainsSandboxAdapter(SandboxTargetAdapter):
    target: SandboxTarget = "jetbrains"

    def info(self) -> SandboxTargetInfo:
        return SandboxTargetInfo(
            target=self.target,
            output_paths=[".aiignore", "~/.junie/allowlist.json (--global)"],
            supports_filesystem=True,
            supports_network_domains=False,
            supports_env_deny=False,
            notes="Manages repo-local `.aiignore` for IntelliJ/PyCharm/WebStorm/Junie; updates `~/.junie/allowlist.json` only with `--global`.",
        )

    def compile(
        self,
        policy: SandboxPolicyConfig,
        cwd: Path,
        *,
        include_global: bool = False,
        home_dir: Path | None = None,
    ) -> list[tuple[Path, str, str, list[str], bool]]:
        results: list[tuple[Path, str, str, list[str], bool]] = []
        aiignore_path = cwd / ".aiignore"
        existing_aiignore = (
            aiignore_path.read_text(encoding="utf-8") if aiignore_path.exists() else ""
        )
        aiignore_warnings: list[str] = []

        repo_patterns: list[str] = []
        skipped_non_repo: list[str] = []
        for entry in policy.deny_read:
            rel = _normalize_repo_relative(entry)
            if rel is not None:
                if rel not in repo_patterns:
                    repo_patterns.append(rel)
            elif entry.strip():
                skipped_non_repo.append(entry.strip())

        if skipped_non_repo:
            aiignore_warnings.append(
                "jetbrains: `.aiignore` only applies to workspace-relative paths; skipped home/absolute entries: "
                + ", ".join(skipped_non_repo)
            )
        if policy.network.mode == "allowlist" or policy.network.allowed_domains:
            aiignore_warnings.append(
                "jetbrains: `.aiignore` does not enforce network domain allowlists (use `junie --sandbox` for OS isolation)."
            )

        block_lines = [
            "# Managed by spechatch sandbox compile — blocks JetBrains AI Assistant & Junie from reading secrets",
            *repo_patterns,
        ]
        rendered_aiignore = _merge_managed_block(
            existing_aiignore,
            start_marker=_AIIGNORE_START,
            end_marker=_AIIGNORE_END,
            block_lines=block_lines,
        )
        results.append((aiignore_path, ".aiignore", rendered_aiignore, aiignore_warnings, False))

        if include_global:
            resolved_home = (home_dir or Path.home()).resolve()
            junie_path = resolved_home / ".junie" / "allowlist.json"
            existing_junie = _load_existing_json_dict(junie_path)
            merged_junie = dict(existing_junie)
            merged_junie.setdefault("defaultBehavior", "ask")

            raw_rules = merged_junie.get("rules")
            rules_obj: dict[str, Any] = dict(raw_rules) if isinstance(raw_rules, dict) else {}

            raw_exec = rules_obj.get("executables")
            exec_obj: dict[str, Any] = dict(raw_exec) if isinstance(raw_exec, dict) else {}
            raw_exec_list = exec_obj.get("rules")
            exec_rules: list[dict[str, Any]] = (
                [r for r in raw_exec_list if isinstance(r, dict)]
                if isinstance(raw_exec_list, list)
                else []
            )
            existing_patterns = {str(r.get("pattern", "")) for r in exec_rules}
            for cmd in policy.allowed_executables:
                cleaned = cmd.strip()
                if not cleaned:
                    continue
                pattern = f"^\\Q{cleaned}\\E$"
                if pattern not in existing_patterns:
                    exec_rules.append({"pattern": pattern, "action": "allow"})
                    existing_patterns.add(pattern)
            exec_obj["rules"] = exec_rules
            rules_obj["executables"] = exec_obj

            rules_obj.setdefault("readSecretFile", {"rules": []})
            merged_junie["rules"] = rules_obj

            results.append(
                (junie_path, "~/.junie/allowlist.json", _dump_json(merged_junie), [], True)
            )

        return results


class VSCodeSandboxAdapter(SandboxTargetAdapter):
    target: SandboxTarget = "vscode"

    def info(self) -> SandboxTargetInfo:
        return SandboxTargetInfo(
            target=self.target,
            output_paths=[".vscode/settings.json"],
            supports_filesystem=False,
            supports_network_domains=False,
            supports_env_deny=False,
            notes="Merges terminal auto-approve commands in `.vscode/settings.json`; full OS isolation requires Dev Containers.",
        )

    def compile(
        self,
        policy: SandboxPolicyConfig,
        cwd: Path,
        *,
        include_global: bool = False,
        home_dir: Path | None = None,
    ) -> list[tuple[Path, str, str, list[str], bool]]:
        del include_global, home_dir
        path = cwd / ".vscode" / "settings.json"
        existing = _load_existing_json_dict(path)
        warnings: list[str] = [
            "vscode: `.vscode/settings.json` only governs terminal command auto-approval; use Dev Containers for OS-level filesystem/network isolation."
        ]

        merged = dict(existing)
        existing_auto = merged.get("chat.tools.terminal.autoApprove")
        auto_approve: dict[str, Any] = (
            dict(existing_auto) if isinstance(existing_auto, dict) else {}
        )
        for cmd in policy.allowed_executables:
            cleaned = cmd.strip()
            if cleaned:
                auto_approve[cleaned] = True
        merged["chat.tools.terminal.autoApprove"] = auto_approve

        return [(path, ".vscode/settings.json", _dump_json(merged), warnings, False)]


SANDBOX_ADAPTERS: dict[SandboxTarget, SandboxTargetAdapter] = {
    "claude-code": ClaudeCodeSandboxAdapter(),
    "cursor": CursorSandboxAdapter(),
    "codex": CodexSandboxAdapter(),
    "jetbrains": JetBrainsSandboxAdapter(),
    "vscode": VSCodeSandboxAdapter(),
}


def list_sandbox_targets() -> list[SandboxTargetInfo]:
    """Return sorted capability metadata for all built-in sandbox targets."""
    return [SANDBOX_ADAPTERS[t].info() for t in SANDBOX_ADAPTERS]


def compile_sandbox_policies(
    config: ProjectConfig,
    cwd: Path,
    *,
    targets: list[str] | None = None,
    dry_run: bool = False,
    check_only: bool = False,
    include_global: bool = False,
    home_dir: Path | None = None,
) -> SandboxCompileReport:
    """Compile `config.sandbox` into IDE-native sandbox/ignore files."""
    policy = config.sandbox
    resolved_targets: list[SandboxTarget] = []

    if targets is not None and len(targets) > 0:
        for raw_t in targets:
            cleaned = raw_t.strip().lower()
            if cleaned not in SANDBOX_ADAPTERS:
                valid = ", ".join(SANDBOX_ADAPTERS.keys())
                raise SandboxError(f"Unknown sandbox target '{raw_t}'. Expected one of: {valid}.")
            typed_t: SandboxTarget = cleaned  # type: ignore[assignment]
            if typed_t not in resolved_targets:
                resolved_targets.append(typed_t)
    else:
        if not policy.enabled:
            return SandboxCompileReport(
                enabled=False,
                targets=[],
                files=[],
                warnings=[
                    "Sandbox compilation is disabled (`sandbox.enabled: false` in spechatch.project.yml). "
                    "Set `sandbox.enabled: true` or pass `--target` to compile."
                ],
                drift_count=0,
                dry_run=dry_run or check_only,
            )
        resolved_targets = list(dict.fromkeys(policy.targets))

    if not resolved_targets:
        return SandboxCompileReport(
            enabled=policy.enabled,
            targets=[],
            files=[],
            warnings=[
                "No sandbox targets configured (`sandbox.targets` is empty). "
                "Add targets in spechatch.project.yml or pass `--target`."
            ],
            drift_count=0,
            dry_run=dry_run or check_only,
        )

    compiled_files: list[CompiledSandboxFile] = []
    all_warnings: list[str] = []
    drift_count = 0
    is_read_only = dry_run or check_only

    for target_name in resolved_targets:
        adapter = SANDBOX_ADAPTERS[target_name]
        outputs = adapter.compile(
            policy,
            cwd,
            include_global=include_global,
            home_dir=home_dir,
        )
        for abs_path, display_path, new_content, file_warnings, global_scope in outputs:
            existed = abs_path.exists()
            old_content = abs_path.read_text(encoding="utf-8") if existed else ""
            diff = _unified_diff(old_content, new_content, display_path)

            if existed and old_content == new_content:
                action: SandboxFileAction = "unchanged"
            elif is_read_only:
                action = "would_update" if existed else "would_create"
                drift_count += 1
            else:
                abs_path.parent.mkdir(parents=True, exist_ok=True)
                abs_path.write_text(new_content, encoding="utf-8")
                action = "update" if existed else "create"

            all_warnings.extend(file_warnings)
            compiled_files.append(
                CompiledSandboxFile(
                    target=target_name,
                    path=abs_path,
                    display_path=display_path,
                    action=action,
                    content=new_content,
                    diff=diff,
                    warnings=file_warnings,
                    global_scope=global_scope,
                )
            )

    return SandboxCompileReport(
        enabled=policy.enabled,
        targets=resolved_targets,
        files=compiled_files,
        warnings=all_warnings,
        drift_count=drift_count,
        dry_run=is_read_only,
    )
