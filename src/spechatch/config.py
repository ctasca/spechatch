"""Pydantic schema, defaults, loader, and serializer for spechatch.project.yml."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from spechatch.i18n import DEFAULT_LOCALE, LocaleError, normalize_locale

StatusCategory = Literal["open", "active", "complete", "closed"]
EnforcementMode = Literal["advisory", "strict"]
_SECRET_PREFIX_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def default_secret_prefix(project: str) -> str:
    """Derive a clean uppercase env-var prefix segment from a project slug."""
    cleaned = re.sub(r"[^A-Z0-9]+", "_", project.strip().upper()).strip("_")
    if not cleaned:
        return "PROJECT"
    if cleaned[0].isdigit():
        return f"P_{cleaned}"
    return cleaned


class ConfigError(Exception):
    """Raised when spechatch.project.yml is missing, malformed, or invalid."""


def _default_kinds() -> dict[str, str]:
    return {
        "epic": "epics",
        "spec": ".",
        "bugfix": "bugfixes",
        "hotfix": "hotfixes",
        "brainstorm": "brainstorms",
        "nice-to-have": "nice-to-have",
        "code-review": "reviews",
    }


def _default_artifacts() -> dict[str, list[str]]:
    return {
        "spec": ["specification.md", "plan.md", "tasks.md"],
        "epic": ["EPIC.md"],
        "bugfix": ["single"],
        "hotfix": ["single"],
        "brainstorm": ["single"],
        "nice-to-have": ["single"],
        "code-review": ["single"],
    }


def _default_counters() -> dict[str, CounterConfig]:
    return {
        "global": CounterConfig(prefix="", start=1, pad=6, step=1),
        "epic": CounterConfig(counter="epic", prefix="E-", start=1, pad=4, step=1),
        "spec": CounterConfig(counter="global"),
        "bugfix": CounterConfig(counter="bugfix", prefix="BUG-", start=1, pad=4, step=1),
        "hotfix": CounterConfig(counter="hotfix", prefix="HF-", start=1, pad=4, step=1),
        "brainstorm": CounterConfig(counter="brainstorm", prefix="BS-", start=1, pad=4, step=1),
        "nice-to-have": CounterConfig(
            counter="nice-to-have", prefix="NTH-", start=1, pad=4, step=1
        ),
        "code-review": CounterConfig(counter="code-review", prefix="CR-", start=1, pad=4, step=1),
        "decision": CounterConfig(counter="decision", prefix="DEC-", start=1, pad=4, step=1),
        "lesson": CounterConfig(counter="lesson", prefix="LL-", start=1, pad=4, step=1),
    }


def _default_status_definitions() -> dict[str, StatusDefinition]:
    return {
        "draft": StatusDefinition(category="open"),
        "clarified": StatusDefinition(category="open", requires_no_ambiguity=True),
        "approved": StatusDefinition(category="open", requires_human_approval=True),
        "in_progress": StatusDefinition(category="active"),
        "in_review": StatusDefinition(category="active"),
        "blocked": StatusDefinition(category="active"),
        "done": StatusDefinition(
            category="complete",
            requires_test=True,
            requires_human_approval=True,
        ),
        "deferred": StatusDefinition(category="closed"),
        "abandoned": StatusDefinition(category="closed"),
        "wont_fix": StatusDefinition(category="closed"),
    }


class PathsConfig(BaseModel):
    specs_dir: str = "specs"
    decisions_dir: str | None = None
    lessons_dir: str | None = None
    constitution_file: str = "specs/constitution.md"
    roadmap_file: str = "specs/ROADMAP.md"
    changelog_file: str = "CHANGELOG.md"
    templates_dir: str = ".spechatch/templates"
    kinds: dict[str, str] = Field(default_factory=_default_kinds)


class CounterConfig(BaseModel):
    counter: str | None = None
    prefix: str | None = None
    start: int | None = Field(default=None, ge=0)
    pad: int | None = Field(default=None, ge=1)
    step: int | None = Field(default=None, ge=1)


class TestRunnerConfig(BaseModel):
    command: str


class TestsConfig(BaseModel):
    required: list[str] = Field(
        default_factory=lambda: ["epic", "spec", "bugfix", "hotfix", "code-review"]
    )
    optional: list[str] = Field(default_factory=lambda: ["brainstorm", "nice-to-have"])
    runners: dict[str, TestRunnerConfig] = Field(default_factory=dict)


class StatusDefinition(BaseModel):
    category: StatusCategory
    requires_test: bool = False
    requires_no_ambiguity: bool = False
    requires_human_approval: bool = False


class StatusesConfig(BaseModel):
    default: str = "draft"
    definitions: dict[str, StatusDefinition] = Field(default_factory=_default_status_definitions)
    transitions: dict[str, list[str]] = Field(default_factory=dict)
    by_kind: dict[str, list[str]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_status_references(self) -> StatusesConfig:
        if self.default not in self.definitions:
            raise ValueError(
                f"Default status '{self.default}' is not declared in statuses.definitions."
            )
        for src, targets in self.transitions.items():
            if src not in self.definitions:
                raise ValueError(
                    f"Transition source status '{src}' is not declared in statuses.definitions."
                )
            for target in targets:
                if target not in self.definitions:
                    raise ValueError(
                        f"Transition target status '{target}' is not declared in statuses.definitions."
                    )
        for kind, names in self.by_kind.items():
            for name in names:
                if name not in self.definitions:
                    raise ValueError(
                        f"Status '{name}' for kind '{kind}' is not declared in statuses.definitions."
                    )
        return self


class HookCommand(BaseModel):
    command: str
    kinds: list[str] | None = None


class HooksConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    before_spec: list[HookCommand] = Field(
        default_factory=list,
        alias="before-spec",
    )
    after_spec: list[HookCommand] = Field(
        default_factory=list,
        alias="after-spec",
    )


class AgentCompilerConfig(BaseModel):
    """Opt-in Universal Agent Rules & Skills Compiler settings (E-0003 / 000060)."""

    enabled: bool = False
    source_dir: str = ".spechatch/agents"
    gitignore_targets: bool = False
    security_gate: bool = True


class AgentsConfig(BaseModel):
    targets: list[str] = Field(default_factory=lambda: ["antigravity", "cursor"])
    skills: list[str] = Field(
        default_factory=lambda: [
            "spechatch-driven-development",
            "spechatch-context",
            "spechatch-checkpoint",
            "spechatch-workspace",
            "spechatch-spec-ops",
            "spechatch-understand",
            "spechatch-roadmap-summarize",
            "spechatch-decisions",
            "spechatch-lessons",
            "spechatch-pull-request",
            "spechatch-ask",
            "spechatch-search",
            "spechatch-link-spec",
            "spechatch-release",
            "spechatch-review",
            "spechatch-security",
            "spechatch-triage",
            "spechatch-onboard",
        ]
    )
    rule_packs: list[str] = Field(default_factory=lambda: ["spechatch-core"])
    pack_dirs: list[str] = Field(default_factory=lambda: [".spechatch/packs"])
    marketplaces: list[str] = Field(default_factory=list)
    compiler: AgentCompilerConfig = Field(default_factory=AgentCompilerConfig)


class CommandTargetConfig(BaseModel):
    description: str = ""
    require_confirmation: bool = False


class CommandEntrypointConfig(BaseModel):
    name: str
    file: str
    invoke: str
    forbid_raw: list[str] = Field(default_factory=list)
    targets: dict[str, CommandTargetConfig] = Field(default_factory=dict)


class CommandsConfig(BaseModel):
    strict: bool = False
    entrypoints: list[CommandEntrypointConfig] = Field(default_factory=list)


SecurityScannerFormat = Literal[
    "ruff-json",
    "pip-audit-json",
    "npm-audit-json",
    "bandit-json",
    "sarif",
    "exit-code",
]
SecuritySeverity = Literal["critical", "high", "medium", "low"]


class SecurityScannerConfig(BaseModel):
    """Single external security scanner entry declared under `security.scanners`."""

    command: str = Field(min_length=1)
    format: SecurityScannerFormat = "exit-code"
    severity: SecuritySeverity = "high"
    timeout_seconds: int = Field(default=300, ge=1)


class SecurityConfig(BaseModel):
    """Optional `security:` configuration block in `spechatch.project.yml`."""

    fail_on: SecuritySeverity = "high"
    scanners: dict[str, SecurityScannerConfig] = Field(default_factory=dict)


SandboxTarget = Literal["claude-code", "cursor", "codex", "jetbrains", "vscode"]
SandboxNetworkMode = Literal["none", "allowlist", "full"]


def _default_sandbox_deny_read() -> list[str]:
    return [
        "~/.config/spechatch/.env",
        ".spechatch/.env",
        ".env",
        ".env.*",
        "~/.ssh",
        "~/.aws",
    ]


class SandboxNetworkConfig(BaseModel):
    """Network isolation settings under `sandbox.network`."""

    mode: SandboxNetworkMode = "none"
    allowed_domains: list[str] = Field(default_factory=list)


class SandboxPolicyConfig(BaseModel):
    """Optional canonical `sandbox:` policy compiled into IDE-native sandbox configs."""

    enabled: bool = False
    fail_if_unavailable: bool = True
    writable_paths: list[str] = Field(default_factory=lambda: ["."])
    deny_read: list[str] = Field(default_factory=_default_sandbox_deny_read)
    deny_write: list[str] = Field(default_factory=list)
    network: SandboxNetworkConfig = Field(default_factory=SandboxNetworkConfig)
    deny_env_vars: list[str] = Field(default_factory=list)
    allowed_executables: list[str] = Field(default_factory=list)
    targets: list[SandboxTarget] = Field(default_factory=list)


class TrackerConfig(BaseModel):
    """External tracker shorthand expansion config under `trackers.<provider>`."""

    base_url: str
    ref_pattern: str | None = None

    @field_validator("base_url", mode="before")
    @classmethod
    def _validate_base_url(cls, v: Any) -> str:
        if not isinstance(v, str) or not v.strip():
            raise ValueError("trackers.<provider>.base_url must be a non-empty URL template")
        cleaned = v.strip()
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("trackers.<provider>.base_url must start with http:// or https://")
        if "{ref}" not in cleaned:
            raise ValueError("trackers.<provider>.base_url must include the '{ref}' placeholder")
        return cleaned

    @field_validator("ref_pattern", mode="before")
    @classmethod
    def _validate_ref_pattern(cls, v: Any) -> str | None:
        if v is None:
            return None
        if not isinstance(v, str) or not v.strip():
            return None
        cleaned = v.strip()
        try:
            re.compile(cleaned)
        except re.error as exc:
            raise ValueError(f"Invalid tracker ref_pattern regex '{cleaned}': {exc}") from exc
        return cleaned


DEFAULT_COVERAGE_IGNORE: tuple[str, ...] = (
    "specs/**",
    "docs/**",
    "*.md",
    "uv.lock",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "Cargo.lock",
    "go.sum",
    "composer.lock",
    ".github/**",
    ".agents/**",
    ".cursor/**",
    ".claude/**",
    ".gitignore",
    "LICENSE",
)


class VerifyConfig(BaseModel):
    """Optional `verify:` configuration block in `spechatch.project.yml`."""

    live_spec_drift: bool = False
    strict_scope: bool = False
    lint_tests: bool = False
    invalidation_depth: Literal["direct", "transitive"] = "direct"
    block_stale_done: bool = False
    max_attempts: int = Field(default=5, ge=1)
    stall_threshold: int = Field(default=2, ge=1)
    coverage: Literal["off", "warn", "strict"] = "off"
    coverage_ignore: list[str] = Field(default_factory=lambda: list(DEFAULT_COVERAGE_IGNORE))

    @field_validator("coverage", mode="before")
    @classmethod
    def _coerce_yaml_off(cls, value: Any) -> Any:
        # PyYAML (YAML 1.1) parses unquoted `coverage: off` as boolean False.
        if value is False:
            return "off"
        return value


class GitConfig(BaseModel):
    """Optional `git:` configuration block in `spechatch.project.yml`."""

    default_base_branch: str | None = None
    default_merge_branch: str | None = None
    default_from_branch: str | None = None
    pr_template: str | None = None
    include_diff_stat: bool = True
    include_spec_ac: bool = True
    auto_check_checklist: bool = True

    @field_validator(
        "default_base_branch",
        "default_merge_branch",
        "default_from_branch",
        "pr_template",
        mode="before",
    )
    @classmethod
    def _clean_optional_str(cls, v: Any) -> str | None:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("git string configuration values must be strings or null")
        cleaned = v.strip()
        return cleaned or None


class ChangelogConfig(BaseModel):
    """Opt-in automatic CHANGELOG.md synchronization settings (000148)."""

    model_config = ConfigDict(extra="forbid")

    auto_sync: bool = False


class ProjectConfig(BaseModel):
    """Top-level spechatch.project.yml configuration model."""

    model_config = ConfigDict(populate_by_name=True)

    schema_version: Literal[1] = 1
    project: str = Field(min_length=1)
    secret_prefix: str | None = None
    locale: str = DEFAULT_LOCALE
    mode: EnforcementMode = "strict"
    paths: PathsConfig = Field(default_factory=PathsConfig)
    artifacts: dict[str, list[str]] = Field(default_factory=_default_artifacts)
    counters: dict[str, CounterConfig] = Field(default_factory=_default_counters)
    tests: TestsConfig = Field(default_factory=TestsConfig)
    statuses: StatusesConfig = Field(default_factory=StatusesConfig)
    hooks: HooksConfig = Field(default_factory=HooksConfig)
    agents: AgentsConfig = Field(default_factory=AgentsConfig)
    commands: CommandsConfig = Field(default_factory=CommandsConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    sandbox: SandboxPolicyConfig = Field(default_factory=SandboxPolicyConfig)
    verify: VerifyConfig = Field(default_factory=VerifyConfig)
    git: GitConfig = Field(default_factory=GitConfig)
    changelog: ChangelogConfig = Field(default_factory=ChangelogConfig)
    trackers: dict[str, TrackerConfig] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_counters(self) -> ProjectConfig:
        if self.secret_prefix is not None:
            cleaned = self.secret_prefix.strip().upper()
            if not _SECRET_PREFIX_RE.match(cleaned):
                raise ValueError(
                    f"Invalid secret_prefix '{self.secret_prefix}'. Must match ^[A-Z][A-Z0-9_]*$."
                )
            self.secret_prefix = cleaned
        try:
            self.locale = normalize_locale(self.locale)
        except LocaleError as exc:
            raise ValueError(str(exc)) from exc
        for name, cfg in self.counters.items():
            if cfg.counter is not None and cfg.counter not in self.counters:
                raise ValueError(f"Counter '{name}' references unknown counter '{cfg.counter}'.")
        return self

    def resolved_decisions_dir(self) -> str:
        """Return configured `paths.decisions_dir` or `<paths.specs_dir>/decisions`."""
        if self.paths.decisions_dir and self.paths.decisions_dir.strip():
            return self.paths.decisions_dir.strip()
        base = self.paths.specs_dir.rstrip("/") or "specs"
        return f"{base}/decisions"

    def resolved_lessons_dir(self) -> str:
        """Return configured `paths.lessons_dir` or `<paths.specs_dir>/lessons`."""
        if self.paths.lessons_dir and self.paths.lessons_dir.strip():
            return self.paths.lessons_dir.strip()
        base = self.paths.specs_dir.rstrip("/") or "specs"
        return f"{base}/lessons"

    def resolve_lesson_counter(self) -> tuple[str, int, int, int]:
        """Return `(prefix, start, pad, step)` for lessons learned."""
        raw = self.counters.get("lesson")
        if raw is None:
            return ("LL-", 1, 4, 1)
        base = self.counters.get(raw.counter) if raw.counter else None
        prefix = (
            raw.prefix
            if raw.prefix is not None
            else (base.prefix if base and base.prefix is not None else "LL-")
        )
        start = (
            raw.start
            if raw.start is not None
            else (base.start if base and base.start is not None else 1)
        )
        pad = raw.pad if raw.pad is not None else (base.pad if base and base.pad is not None else 4)
        step = (
            raw.step
            if raw.step is not None
            else (base.step if base and base.step is not None else 1)
        )
        return (prefix, start, pad, step)

    def resolve_decision_counter(self) -> tuple[str, int, int, int]:
        """Return `(prefix, start, pad, step)` for architectural decisions."""
        raw = self.counters.get("decision")
        if raw is None:
            return ("DEC-", 1, 4, 1)
        base = self.counters.get(raw.counter) if raw.counter else None
        prefix = (
            raw.prefix
            if raw.prefix is not None
            else (base.prefix if base and base.prefix is not None else "DEC-")
        )
        start = (
            raw.start
            if raw.start is not None
            else (base.start if base and base.start is not None else 1)
        )
        pad = raw.pad if raw.pad is not None else (base.pad if base and base.pad is not None else 4)
        step = (
            raw.step
            if raw.step is not None
            else (base.step if base and base.step is not None else 1)
        )
        return (prefix, start, pad, step)


def default_project_config(project: str, *, locale: str = DEFAULT_LOCALE) -> ProjectConfig:
    """Create a ProjectConfig populated with built-in defaults."""
    cfg = ProjectConfig(
        project=project,
        secret_prefix=default_secret_prefix(project),
        locale=normalize_locale(locale),
    )
    cfg.paths.decisions_dir = "specs/decisions"
    return cfg


def load_project_config(path: Path) -> ProjectConfig:
    """Load and validate a spechatch.project.yml file."""
    if not path.is_file():
        raise ConfigError(
            f"Configuration file not found: {path}. Run 'spechatch init' to create one."
        )

    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Failed to read configuration file {path}: {exc}") from exc

    try:
        data: Any = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigError(f"Configuration file {path} must contain a YAML mapping at the root.")

    try:
        return ProjectConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"Invalid configuration in {path}:\n{exc}") from exc


def render_project_config_yaml(config: ProjectConfig) -> str:
    """Serialize a ProjectConfig to clean, human-editable YAML."""
    payload = config.model_dump(mode="json", by_alias=True, exclude_none=True)
    header = "# spechatch.project.yml (repo root; override path via SPECHATCH_CONFIG)\n"
    body = yaml.safe_dump(payload, sort_keys=False, default_flow_style=False, width=100)
    return header + body
