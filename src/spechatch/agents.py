"""Bundled SDD skills & rule packs renderer, non-destructive syncer, and Cursor mirror."""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.config import (
    ProjectConfig,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.i18n import t

MANAGED_MARKER = "<!-- managed-by: spechatch -->"

AVAILABLE_TARGETS: tuple[str, ...] = (
    "antigravity",
    "cursor",
    "claude",
    "codex",
    "copilot",
)

CatalogKind = Literal["skill", "rule_pack"]
CatalogTier = Literal["core", "methodology", "tooling", "custom"]


@dataclass(frozen=True)
class CatalogEntry:
    """Metadata describing a bundled optional or core skill / rule pack."""

    name: str
    kind: CatalogKind
    tier: CatalogTier
    summary: str


SKILL_CATALOG: tuple[CatalogEntry, ...] = (
    CatalogEntry(
        name="spechatch-driven-development",
        kind="skill",
        tier="core",
        summary="End-to-end Spec-Driven Development workflow (specify, clarify, plan, tasks, verify).",
    ),
    CatalogEntry(
        name="spechatch-context",
        kind="skill",
        tier="core",
        summary="Start-of-session SDD orientation (constitution, active specs, roadmap, branch status).",
    ),
    CatalogEntry(
        name="spechatch-checkpoint",
        kind="skill",
        tier="core",
        summary="Start-of-session readiness checkpoint: gather SDD context, load the spechatch-driven-development workflow, verify MCP server and Incubator health, and check Git branch state.",
    ),
    CatalogEntry(
        name="spechatch-sync-cursor",
        kind="skill",
        tier="core",
        summary="Keep .agents/rules/*.md synchronized with .cursor/rules/*.mdc mirrors.",
    ),
    CatalogEntry(
        name="spechatch-understand",
        kind="skill",
        tier="core",
        summary="Explain what was implemented for any spec, epic, bugfix, or hotfix (technical or non-technical) grounded in spechatch understand.",
    ),
    CatalogEntry(
        name="spechatch-roadmap-summarize",
        kind="skill",
        tier="core",
        summary="Generate audience-aware roadmap, release, sprint, or executive summaries grounded in spechatch roadmap summarize.",
    ),
    CatalogEntry(
        name="spechatch-decisions",
        kind="skill",
        tier="core",
        summary="Query, record, supersede, or deprecate architectural decisions (DEC-*) and rejected alternatives grounded in spechatch decisions.",
    ),
    CatalogEntry(
        name="spechatch-lessons",
        kind="skill",
        tier="core",
        summary="Capture, query, retire, and promote file-scoped retrospective lessons learned (LL-*) grounded in spechatch lessons.",
    ),
    CatalogEntry(
        name="spechatch-retro",
        kind="skill",
        tier="core",
        summary="Run evidence-based sprint, release, or epic retrospectives grounded in spechatch retro and turn friction/defect findings into LL-* lessons or DEC-* decisions.",
    ),
    CatalogEntry(
        name="spechatch-pull-request",
        kind="skill",
        tier="core",
        summary="Prepare deterministic, template-backed Pull Request titles and ready-to-paste descriptions grounded in spechatch git pr.",
    ),
    CatalogEntry(
        name="spechatch-ask",
        kind="skill",
        tier="core",
        summary="Answer questions about spechatch CLI commands, configuration, workflows, and Incubator grounded in spechatch ask (spechatch.dev/guides).",
    ),
    CatalogEntry(
        name="spechatch-search",
        kind="skill",
        tier="core",
        summary="Search local specs, bugfixes, epics, and DEC-* decisions deterministically grounded in spechatch search and spechatch_context(query=...).",
    ),
    CatalogEntry(
        name="spechatch-link-spec",
        kind="skill",
        tier="core",
        summary="Link one or more specs to external trackers, PRs, GitHub Projects, or docs via spechatch link and resolve reverse lookups locally or with Incubator.",
    ),
    CatalogEntry(
        name="spechatch-release",
        kind="skill",
        tier="core",
        summary="Run end-to-end TDLE release readiness: verify --lint-tests, test run, security audit, SemVer bump, ROADMAP/CHANGELOG sync, and SHA-256 spechatch attest bundle.",
    ),
    CatalogEntry(
        name="spechatch-review",
        kind="skill",
        tier="core",
        summary="Perform a spec-grounded PR/diff review using spechatch verify --diff --lint-tests, BDD AC coverage, active DEC-* decisions, security audit, and ci summary.",
    ),
    CatalogEntry(
        name="spechatch-security",
        kind="skill",
        tier="core",
        summary="Run SpecHatch's defense-in-depth security & sandbox workflow: security audit, security scan (SARIF), sandbox compile --dry-run, and doctor/spechatch_doctor auth hygiene.",
    ),
    CatalogEntry(
        name="spechatch-triage",
        kind="skill",
        tier="core",
        summary="Triage bugs and incidents using spechatch search, spechatch link list, bugfix/hotfix allocation, failing regression tests (--lint-tests), and test attribution.",
    ),
    CatalogEntry(
        name="spechatch-onboard",
        kind="skill",
        tier="core",
        summary="Give a new teammate or brownfield repo a 5-minute SDD tour via setup summarize, config show, board/status, doctor, decisions list, incubator init, and hatch --dry-run.",
    ),
    CatalogEntry(
        name="spechatch-setup-wizard",
        kind="skill",
        tier="core",
        summary="Interactive zero-CLI setup wizard for new or brownfield repos: scans stack, generates constitution, syncs IDE skills/rules, optionally hatches starter specs & CI, and runs doctor.",
    ),
    CatalogEntry(
        name="spechatch-workspace",
        kind="skill",
        tier="core",
        summary="Zero-CLI workspace & pack manager: edit spechatch.project.yml via spechatch config, manage/import/market skills & rules via spechatch agents, launch spechatch board, install hooks, scaffold Makefile/justfile, and self-update.",
    ),
    CatalogEntry(
        name="spechatch-spec-ops",
        kind="skill",
        tier="core",
        summary="Zero-CLI spec maintenance & recovery: promote BS-*/NTH-* specs, open living revisions (revise), clear needs_revalidation (revalidate), resolve duplicate ID/ROADMAP merge conflicts (resolve), and sync offline DRAFT-* specs.",
    ),
    CatalogEntry(
        name="spechatch-incubator-ops",
        kind="skill",
        tier="core",
        summary="Opt-in Team Incubator ops: self-host setup (incubator init, healthcheck/ping), RBAC & admin (user/project/member/key/audit, admin), actionable webhooks (webhook add/test/deliveries), and safe masked secret inspection (secret list).",
    ),
    CatalogEntry(
        name="spechatch-code-review",
        kind="skill",
        tier="methodology",
        summary="Spec-to-diff code review checklist (correctness, edge cases, contracts, coverage).",
    ),
    CatalogEntry(
        name="spechatch-bug-triage",
        kind="skill",
        tier="methodology",
        summary="Disciplined root-cause bug workflow (reproduce, isolate, regression test, bugfix spec).",
    ),
    CatalogEntry(
        name="spechatch-safe-refactor",
        kind="skill",
        tier="methodology",
        summary="Behavior-preserving refactoring with characterization tests and small verified steps.",
    ),
    CatalogEntry(
        name="spechatch-security-review",
        kind="skill",
        tier="methodology",
        summary="Security review checklist (secrets, authn/authz, input validation, exposure).",
    ),
    CatalogEntry(
        name="spechatch-semver",
        kind="skill",
        tier="methodology",
        summary="Semantic Versioning (PATCH/MINOR/MAJOR) bump workflow, manifest sync, and pre-commit check.",
    ),
    CatalogEntry(
        name="spechatch-architecture-design",
        kind="skill",
        tier="methodology",
        summary="Evaluate trade-offs (ADR-style), module boundaries, and pragmatic design patterns in plan.md.",
    ),
    CatalogEntry(
        name="spechatch-accessibility-audit",
        kind="skill",
        tier="methodology",
        summary="WCAG 2.1 AA accessibility audit checklist (semantics, keyboard, ARIA, contrast, motion).",
    ),
    CatalogEntry(
        name="spechatch-bdd-testing",
        kind="skill",
        tier="methodology",
        summary="Framework-agnostic BDD/Gherkin workflow: translate spec ACs into reusable .feature files and composable step definitions.",
    ),
    CatalogEntry(
        name="spechatch-planning-poker",
        kind="skill",
        tier="methodology",
        summary="Interactive Human-AI Agile Planning Poker using strict Fibonacci cards (1, 2, 3, 5, 8, 13, 21, ?) with blind reveal, divergence debate, and persistence via spechatch estimate.",
    ),
    CatalogEntry(
        name="spechatch-domain-driven-design",
        kind="skill",
        tier="methodology",
        summary="Strategic & Tactical DDD workflow: Event Storming, Ubiquitous Language, Bounded Contexts, Context Maps, Aggregates, Value Objects, Domain Events, and Hexagonal/CQRS boundaries.",
    ),
    CatalogEntry(
        name="spechatch-hatch",
        kind="skill",
        tier="methodology",
        summary="Brownfield SDD onboarding workflow: discover surfaces with spechatch hatch --dry-run --json, prioritize modules, scaffold draft specs, and resolve ambiguities with spechatch clarify.",
    ),
    CatalogEntry(
        name="spechatch-blueprint",
        kind="skill",
        tier="methodology",
        summary="Greenfield & major-initiative architecture blueprinting: scaffold blueprint.md via spechatch create blueprint, record DEC-* trade-offs, and decompose phases into Epics and child Specs.",
    ),
)

RULE_PACK_CATALOG: tuple[CatalogEntry, ...] = (
    CatalogEntry(
        name="spechatch-core",
        kind="rule_pack",
        tier="core",
        summary="Core SDD guardrails (spec-first, roadmap registration, incubator lifecycle).",
    ),
    CatalogEntry(
        name="gitflow",
        kind="rule_pack",
        tier="core",
        summary="Never implement on main/develop; branch via GitFlow and Conventional Commits.",
    ),
    CatalogEntry(
        name="quality-gate",
        kind="rule_pack",
        tier="core",
        summary="Enforce canonical quality-gate checks before every git commit.",
    ),
    CatalogEntry(
        name="release",
        kind="rule_pack",
        tier="core",
        summary="Synchronize SemVer version bumps across manifests before release commits.",
    ),
    CatalogEntry(
        name="conventional-commits",
        kind="rule_pack",
        tier="methodology",
        summary="Atomic git commits formatted with Conventional Commits and breaking-change markers.",
    ),
    CatalogEntry(
        name="tdd-first",
        kind="rule_pack",
        tier="methodology",
        summary="Write failing automated tests before production code; never weaken assertions.",
    ),
    CatalogEntry(
        name="security-hygiene",
        kind="rule_pack",
        tier="methodology",
        summary="Baseline security guardrails (no hardcoded secrets, parameterized queries, input validation).",
    ),
    CatalogEntry(
        name="sql-migrations",
        kind="rule_pack",
        tier="methodology",
        summary="Forward-only/reversible database migrations; never mutate applied migrations.",
    ),
    CatalogEntry(
        name="docs-sync",
        kind="rule_pack",
        tier="methodology",
        summary="Keep README.md, .env.example, and API/CLI docs synchronized with code changes.",
    ),
    CatalogEntry(
        name="always-bump-semver",
        kind="rule_pack",
        tier="methodology",
        summary="Always bump SemVer before git commit by triggering the spechatch-semver skill.",
    ),
    CatalogEntry(
        name="acceptance-criteria",
        kind="rule_pack",
        tier="methodology",
        summary="Write testable Acceptance Criteria in GIVEN / WHEN / THEN (BDD) format across specs.",
    ),
    CatalogEntry(
        name="clean-code",
        kind="rule_pack",
        tier="methodology",
        summary="Small SRP functions, guard clauses, clear naming, no dead code or silent exception swallowing.",
    ),
    CatalogEntry(
        name="design-patterns",
        kind="rule_pack",
        tier="methodology",
        summary="SOLID principles, composition over inheritance, and pragmatic patterns only when justified (KISS/YAGNI).",
    ),
    CatalogEntry(
        name="accessibility",
        kind="rule_pack",
        tier="methodology",
        summary="WCAG 2.1 AA UI guardrails (semantic HTML, keyboard focus, labels/alt text, contrast, valid ARIA).",
    ),
    CatalogEntry(
        name="domain-driven-design",
        kind="rule_pack",
        tier="methodology",
        summary="DDD guardrails (Ubiquitous Language, Bounded Contexts/ACLs, small Aggregates by ID, immutable Value Objects, framework-free domain core).",
    ),
    CatalogEntry(
        name="typed-config",
        kind="rule_pack",
        tier="methodology",
        summary="Centralize runtime env vars in typed settings (no scattered os.getenv/process.env); keep .env.example and config docs in sync.",
    ),
    CatalogEntry(
        name="python-uv",
        kind="rule_pack",
        tier="tooling",
        summary="Modern Python + uv discipline (uv run / uv add, typed code, ruff/mypy).",
    ),
    CatalogEntry(
        name="typescript-strict",
        kind="rule_pack",
        tier="tooling",
        summary="Strict TypeScript discipline (noImplicitAny, explicit interfaces, lockfile hygiene).",
    ),
    CatalogEntry(
        name="go-standard",
        kind="rule_pack",
        tier="tooling",
        summary="Idiomatic Go tooling (gofmt, go vet, %w error wrapping, table-driven tests).",
    ),
    CatalogEntry(
        name="rust-cargo",
        kind="rule_pack",
        tier="tooling",
        summary="Idiomatic Rust + Cargo (cargo fmt, clippy -D warnings, Result over unwrap).",
    ),
)

AVAILABLE_SKILLS: tuple[str, ...] = tuple(entry.name for entry in SKILL_CATALOG)
AVAILABLE_RULE_PACKS: tuple[str, ...] = tuple(entry.name for entry in RULE_PACK_CATALOG)

_LOCALIZED_SKILLS: dict[str, str] = {
    entry.name: entry.summary for entry in SKILL_CATALOG if entry.tier != "core"
}
_LOCALIZED_RULE_PACKS: dict[str, str] = {
    entry.name: entry.summary for entry in RULE_PACK_CATALOG if entry.tier != "core"
}


def _safe_pack_name(name: str) -> bool:
    return bool(name) and "/" not in name and "\\" not in name and name not in (".", "..")


def _resolve_pack_dirs(config: ProjectConfig, cwd: Path) -> list[Path]:
    resolved: list[Path] = []
    for raw in config.agents.pack_dirs:
        if not raw or not raw.strip():
            continue
        p = Path(raw).expanduser()
        candidate = p.resolve() if p.is_absolute() else (cwd / p).resolve()
        if candidate.is_dir() and candidate not in resolved:
            resolved.append(candidate)
    return resolved


def _extract_frontmatter_summary(text: str, fallback: str) -> str:
    if text.startswith("---\n"):
        end_idx = text.find("\n---\n", 4)
        if end_idx != -1:
            fm_block = text[4:end_idx]
            for line in fm_block.splitlines():
                stripped = line.strip()
                if stripped.lower().startswith("description:"):
                    val = stripped[len("description:") :].strip().strip('"').strip("'")
                    if val:
                        return val
    return fallback


def _substitute_pack_tokens(text: str, config: ProjectConfig) -> str:
    tokens = {
        "{{project}}": config.project,
        "{{specs_dir}}": config.paths.specs_dir,
        "{{constitution_file}}": config.paths.constitution_file,
        "{{roadmap_file}}": config.paths.roadmap_file,
        "{{locale}}": config.locale,
        "{{mode}}": config.mode,
    }
    rendered = text
    for token, value in tokens.items():
        rendered = rendered.replace(token, value)
    return rendered


def _ensure_managed_marker(text: str) -> str:
    if MANAGED_MARKER in text:
        return text if text.endswith("\n") else text + "\n"
    if text.startswith("---\n"):
        end_idx = text.find("\n---\n", 4)
        if end_idx != -1:
            head = text[: end_idx + 5]
            rest = text[end_idx + 5 :].lstrip("\n")
            out = f"{head}{MANAGED_MARKER}\n\n{rest}"
            return out if out.endswith("\n") else out + "\n"
    out = f"{MANAGED_MARKER}\n\n{text}"
    return out if out.endswith("\n") else out + "\n"


def discover_custom_packs(
    config: ProjectConfig,
    cwd: Path,
) -> tuple[dict[str, Path], dict[str, list[Path]]]:
    """Discover custom skills (`skills/<name>/SKILL.md`) and rule packs (`rules/<name>.md` or `rules/<name>/*.md`).

    Earlier entries in `config.agents.pack_dirs` take precedence over later ones.
    """
    custom_skills: dict[str, Path] = {}
    custom_rule_packs: dict[str, list[Path]] = {}

    for pack_dir in _resolve_pack_dirs(config, cwd):
        skills_root = pack_dir / "skills"
        if skills_root.is_dir():
            for child in sorted(skills_root.iterdir()):
                if not child.is_dir() or not _safe_pack_name(child.name):
                    continue
                skill_md = child / "SKILL.md"
                if skill_md.is_file() and child.name not in custom_skills:
                    try:
                        skill_md.resolve().relative_to(pack_dir)
                    except ValueError:
                        continue
                    custom_skills[child.name] = skill_md

        rules_root = pack_dir / "rules"
        if rules_root.is_dir():
            for child in sorted(rules_root.iterdir()):
                if child.is_file() and child.suffix == ".md":
                    pack_name = child.stem
                    if not _safe_pack_name(pack_name) or pack_name in custom_rule_packs:
                        continue
                    try:
                        child.resolve().relative_to(pack_dir)
                    except ValueError:
                        continue
                    custom_rule_packs[pack_name] = [child]
                elif child.is_dir() and _safe_pack_name(child.name):
                    if child.name in custom_rule_packs:
                        continue
                    md_files: list[Path] = []
                    for md in sorted(child.glob("*.md")):
                        if not md.is_file():
                            continue
                        try:
                            md.resolve().relative_to(pack_dir)
                        except ValueError:
                            continue
                        md_files.append(md)
                    if md_files:
                        custom_rule_packs[child.name] = md_files

        # Also support self-contained org packs at <pack_dir>/<pack_name>/{rules,skills}/ (000063)
        for child in sorted(pack_dir.iterdir()):
            if (
                not child.is_dir()
                or child.name in ("rules", "skills")
                or not _safe_pack_name(child.name)
            ):
                continue
            nested_rules = child / "rules"
            if nested_rules.is_dir() and child.name not in custom_rule_packs:
                md_files = [md for md in sorted(nested_rules.glob("*.md")) if md.is_file()]
                if md_files:
                    custom_rule_packs[child.name] = md_files
            nested_skills = child / "skills"
            if nested_skills.is_dir():
                for sk_dir in sorted(nested_skills.iterdir()):
                    if (
                        sk_dir.is_dir()
                        and _safe_pack_name(sk_dir.name)
                        and (sk_dir / "SKILL.md").is_file()
                        and sk_dir.name not in custom_skills
                    ):
                        custom_skills[sk_dir.name] = sk_dir / "SKILL.md"

    return custom_skills, custom_rule_packs


SyncAction = Literal["create", "update", "unchanged", "delete", "skipped_unmanaged"]
FileStatus = Literal["synced", "drifted", "missing", "unmanaged"]


class AgentSyncError(Exception):
    """Raised when an unknown skill or rule pack is requested."""


class SyncItemResult(BaseModel):
    """Outcome for a single file during a sync operation."""

    path: Path
    action: SyncAction
    diff: str | None = None


class SyncReport(BaseModel):
    """Aggregated outcomes from a sync_skills or sync_rules run."""

    items: list[SyncItemResult] = Field(default_factory=list)


class AgentAssetStatus(BaseModel):
    """Live sync status of a configured skill or rule."""

    name: str
    kind: Literal["skill", "rule"]
    path: Path
    status: FileStatus


def _format_commands_block(config: ProjectConfig) -> list[str]:
    if not config.commands.entrypoints:
        return ["- Use the repository's configured build/test commands."]

    lines: list[str] = []
    for ep in config.commands.entrypoints:
        if ep.targets:
            for target_name, target_cfg in ep.targets.items():
                cmd = ep.invoke.replace("{target}", target_name)
                desc = f" — {target_cfg.description}" if target_cfg.description else ""
                confirm = (
                    " *(requires user confirmation)*" if target_cfg.require_confirmation else ""
                )
                lines.append(f"- `{cmd}`{desc}{confirm}")
        else:
            lines.append(f"- `{ep.invoke}` (see `{ep.file}`)")
    return lines


def _find_entrypoint_command(
    config: ProjectConfig, target_name: str, fallback: str
) -> tuple[str, bool]:
    for ep in config.commands.entrypoints:
        if target_name in ep.targets:
            target_cfg = ep.targets[target_name]
            return ep.invoke.replace("{target}", target_name), target_cfg.require_confirmation
    return fallback, target_name == "check"


def _render_skill_sdd(config: ProjectConfig) -> str:
    kinds_list = ", ".join(f"`{k}` (`{v}`)" for k, v in config.paths.kinds.items())
    req_tests = ", ".join(f"`{k}`" for k in config.tests.required) or "none"
    cmd_lines = "\n".join(_format_commands_block(config))
    decisions_dir = config.resolved_decisions_dir()
    lessons_dir = config.resolved_lessons_dir()

    return f"""---
name: spechatch-driven-development
description: "End-to-end Spec-Driven Development (SDD) workflow for {config.project} using spechatch: constitution guardrails, active architectural decisions, specify, clarify, inspect, plan, atomic tasks, implementation, verification, and roadmap sync."
---
{MANAGED_MARKER}

# Spec-Driven Development (`{config.project}`)

Follow this phased SDD workflow for every feature, bugfix, hotfix, or architectural change in `{config.project}`.

## Project Layout (from `spechatch.project.yml`)
- **Constitution:** `{config.paths.constitution_file}`
- **Specs Directory:** `{config.paths.specs_dir}`
- **Decisions Directory:** `{decisions_dir}`
- **Lessons Directory:** `{lessons_dir}`
- **Roadmap File:** `{config.paths.roadmap_file}`
- **Enforcement Mode:** `{config.mode}`
- **Configured Kinds:** {kinds_list}
- **Test-Required Kinds:** {req_tests}

## Workflow Phases
1. **Constitution, Decisions & Lessons (Phase 0):** Read `{config.paths.constitution_file}` and call `spechatch_context` (or run `spechatch decisions list` / `spechatch lessons list`) to load active architectural decisions, rejected alternatives, and scoped retrospective lessons (`LL-*`) before drafting or editing code.
2. **Specify (Phase 1):** Allocate specs via `spechatch new` / `spechatch_new_spec` (never invent ad-hoc IDs) — or bootstrap starter draft specs on an existing brownfield codebase with `spechatch hatch --dry-run` / `spechatch hatch -i`; define clear intent, scope/non-goals, and testable BDD (`GIVEN / WHEN / THEN`) or EARS acceptance criteria in `{config.paths.specs_dir}`.
3. **Clarify & Inspect (Phase 2):** Run `spechatch clarify <id>` / `spechatch_clarify` and `spechatch inspect <id>` / `spechatch_verify(mode="inspect")` — resolve edge cases, empty states, and error handling with zero unresolved `[NEEDS CLARIFICATION]` markers or template conformance errors.
4. **Plan, Estimate & Tasks (Phases 3–4):** Translate intent into `plan.md` (architecture, contracts, tests) and `tasks.md` (small, dependency-ordered chunks), optionally size complexity with `/spechatch-planning-poker` / `spechatch estimate <id> <points>`, then pause for human checkpoint approval. For multi-spec epics, inspect progress or claim the next unblocked child via `spechatch_epic(epic_id=..., action="status"|"next")`.
5. **Implement, Verify & Sync (Phases 5–6):** Always transition spec statuses via `spechatch_spec_lifecycle(action="transition", spec_id=..., status=...)` (or `spechatch transition <id> <status>`) — never hand-edit `status:` without syncing — so `{config.paths.roadmap_file}`, Incubator, and the Live Spec Board (`spechatch board` / `spechatch board --local`) reflect every phase (`approved`, `in_progress`, `in_review`, `done`) in real time. Execute tasks on a feature branch; run `spechatch verify --staged --lint-tests` / `spechatch_verify(mode="verify", staged=True)` (or `spechatch verify --diff <base> --lint-tests --coverage` / `spechatch ci pr-comment` in CI/PRs; `scope:` globs enforce `verify.live_spec_drift`, `verify.strict_scope`, `verify.lint_tests`, and `verify.coverage` alongside governed-file decision & lesson reminders); run `spechatch test run` / `spechatch_test_run` for test-required kinds ({req_tests}) so JUnit health is attributed; check off acceptance criteria; and sync `{config.paths.roadmap_file}` / `CHANGELOG.md` via `spechatch roadmap sync` / `spechatch_roadmap_sync` and `spechatch_version(action="bump", changelog=True)` before committing.

## Canonical Project Commands
{cmd_lines}
"""


def _render_skill_context(config: ProjectConfig) -> str:
    decisions_dir = config.resolved_decisions_dir()
    lessons_dir = config.resolved_lessons_dir()
    rules_dir = (
        f"{config.agents.compiler.source_dir.rstrip('/')}/rules/"
        if config.agents.compiler.enabled
        else ".agents/rules/"
    )

    return f"""---
name: spechatch-context
description: "Start-of-session Spec-Driven Development (SDD) orientation for {config.project}: runs spechatch_context/status, loads constitution guardrails, active architectural decisions, scoped lessons learned (LL-*), active specs, roadmap/drift health, git branch status, and repo rules."
---
{MANAGED_MARKER}

# Gather SDD Context (`{config.project}`)

Run this quick orientation checklist at the start of any work session:

1. **Automated Orientation (MCP / CLI):** Call `spechatch_context` (passing `spec_id` or `touched_files` when known) — or run `spechatch status` / `spechatch board --local` if MCP is unavailable — to load constitution hash, active specs, active architectural decisions, and any parse errors in one step.
2. **Constitution Guardrails:** Read `{config.paths.constitution_file}` to load immutable stack, architecture, and security constraints.
3. **Active Architectural Decisions & Lessons Learned:** Review `active_decisions` (`spechatch decisions list` / `{decisions_dir}`) and `active_lessons` (`spechatch lessons list` / `{lessons_dir}`) to respect deliberate choices, **rejected alternatives**, and file-scoped retrospective guardrails (`LL-*`) before editing code.
4. **Git State:** Run `git status` and `git branch` to inspect the working tree and confirm you are on an appropriate branch for this repository's branching convention (avoiding direct edits on protected/default branches unless allowed by repository rules).
5. **Active Specs, Epics, Roadmap & Health:** Inspect `{config.paths.roadmap_file}` (if present) and active spec folders under `{config.paths.specs_dir}` (or call `spechatch_epic(epic_id=..., action="status"|"next")` for multi-spec epics); run `spechatch verify` / `spechatch_verify`, `spechatch doctor` / `spechatch_doctor`, or `spechatch config show` if drift, stale decision scopes, or connectivity issues are flagged.
6. **Repository Rules:** Review active rules in `{rules_dir}` so all workflow gates (testing, branching, SemVer, command entrypoints) are respected.
"""


def _render_skill_sync_cursor(config: ProjectConfig) -> str:
    compiler_note = ""
    if config.agents.compiler.enabled:
        source_rules = f"{config.agents.compiler.source_dir.rstrip('/')}/rules/"
        compiler_note = f"""
## Universal Agent Compiler Mode (Active)
This repository has `agents.compiler.enabled: true`. Edit source rules under `{source_rules}` (not `.agents/rules/` directly) and recompile all configured IDE targets (including `.cursor/rules/*.mdc`) with:

```bash
spechatch agents compile
```
"""
    return f"""---
name: spechatch-sync-cursor
description: "Use when creating, modifying, updating, or deleting rule files in .agents/rules to synchronize them into .cursor/rules/*.mdc (via spechatch rules sync, spechatch agents compile, or direct mirroring)."
---
{MANAGED_MARKER}

# Sync Rules to Cursor (`{config.project}`)

Keep Antigravity rules (`.agents/rules/*.md`) and Cursor rules (`.cursor/rules/*.mdc`) in lockstep.
{compiler_note}
## Preferred Method
Run the deterministic `spechatch` CLI sync command after creating, updating, or deleting any rule in `.agents/rules/`:

```bash
spechatch rules sync
```

This mirrors every `.agents/rules/<name>.md` file (including project-owned custom rules) to `.cursor/rules/<name>.mdc` with identical frontmatter and content, and prunes `.cursor/rules/*.mdc` mirrors for deleted rules.

## Manual Fallback
If the CLI is unavailable:
1. Copy `.agents/rules/<name>.md` verbatim to `.cursor/rules/<name>.mdc`.
2. Delete `.cursor/rules/<name>.mdc` whenever `.agents/rules/<name>.md` is removed.
"""


def render_skill(
    name: str,
    config: ProjectConfig,
    *,
    locale: str | None = None,
    cwd: Path | None = None,
) -> str:
    """Render a bundled or custom skill's SKILL.md content parameterized from ProjectConfig."""
    if not _safe_pack_name(name):
        raise AgentSyncError(f"Invalid skill name '{name}'.")
    if cwd is not None:
        custom_skills, _ = discover_custom_packs(config, cwd)
        if name in custom_skills:
            raw = custom_skills[name].read_text(encoding="utf-8")
            return _ensure_managed_marker(_substitute_pack_tokens(raw, config))
    if name == "spechatch-driven-development":
        return _render_skill_sdd(config)
    if name == "spechatch-context":
        return _render_skill_context(config)
    if name == "spechatch-sync-cursor":
        return _render_skill_sync_cursor(config)
    if (
        name
        in (
            "spechatch-checkpoint",
            "spechatch-understand",
            "spechatch-roadmap-summarize",
            "spechatch-decisions",
            "spechatch-lessons",
            "spechatch-retro",
            "spechatch-pull-request",
            "spechatch-ask",
            "spechatch-search",
            "spechatch-link-spec",
            "spechatch-release",
            "spechatch-review",
            "spechatch-security",
            "spechatch-triage",
            "spechatch-onboard",
            "spechatch-setup-wizard",
            "spechatch-workspace",
            "spechatch-spec-ops",
            "spechatch-incubator-ops",
        )
        or name in _LOCALIZED_SKILLS
    ):
        active_locale = locale or config.locale
        bump_cmd, _ = _find_entrypoint_command(config, "bump-version", "make bump-version")
        check_cmd, _ = _find_entrypoint_command(config, "check", "make check")
        extra_vars: dict[str, object] = {}
        if name == "spechatch-setup-wizard":
            from spechatch.wizard_steps import wizard_skill_template_vars

            extra_vars.update(wizard_skill_template_vars())
        body = t(
            f"skill.{name}.body",
            locale=active_locale,
            project=config.project,
            bump_cmd=bump_cmd,
            check_cmd=check_cmd,
            constitution_file=config.paths.constitution_file,
            specs_dir=config.paths.specs_dir,
            decisions_dir=config.resolved_decisions_dir(),
            lessons_dir=config.resolved_lessons_dir(),
            roadmap_file=config.paths.roadmap_file,
            **extra_vars,
        )
        description = _LOCALIZED_SKILLS.get(
            name,
            next((entry.summary for entry in SKILL_CATALOG if entry.name == name), ""),
        )
        return f"""---
name: {name}
description: {json.dumps(description, ensure_ascii=False)}
---
{MANAGED_MARKER}

{body}
"""
    available = ", ".join(AVAILABLE_SKILLS)
    raise AgentSyncError(f"Unknown bundled skill '{name}'. Available skills: {available}")


def _render_rule_spec_first(config: ProjectConfig) -> str:
    def _format_kind_path(subdir: str) -> str:
        clean = subdir.strip().strip("/")
        if not clean or clean == ".":
            return f"{config.paths.specs_dir}/"
        return f"{config.paths.specs_dir}/{clean}"

    decisions_dir = config.resolved_decisions_dir()
    lessons_dir = config.resolved_lessons_dir()
    kinds_lines = "\n".join(
        f"- `{kind}` → `{_format_kind_path(subdir)}` (artifacts: {', '.join(config.artifacts.get(kind, ['single']))})"
        for kind, subdir in config.paths.kinds.items()
    )
    return f"""---
trigger: always_on
---
{MANAGED_MARKER}

Author and revise specifications under `{config.paths.specs_dir}` before implementing code changes in `{config.project}`.

## Rules:
- Always read `{config.paths.constitution_file}` and review active Architectural Decisions (`{decisions_dir}` / `spechatch decisions list`) and Lessons Learned (`{lessons_dir}` / `spechatch lessons list`) before drafting a new spec or architectural plan.
- Place each spec in its configured folder under `{config.paths.specs_dir}`:
{kinds_lines}
- Resolve ambiguities, edge cases, and error handling before starting implementation.
- For post-merge behavioral changes, revise the spec first so specifications stay aligned with code.
"""


def _render_rule_roadmap(config: ProjectConfig) -> str:
    complete_statuses = [
        name for name, defn in config.statuses.definitions.items() if defn.category == "complete"
    ]
    complete_list = ", ".join(f"`{s}`" for s in complete_statuses) or "`done`"
    req_tests = ", ".join(f"`{k}`" for k in config.tests.required) or "none"

    roadmap_desc = (
        f"Regenerate {config.paths.roadmap_file} via spechatch roadmap sync when specs complete "
        "or decisions change, attribute linked test results, and check off completed acceptance "
        "criteria."
    )
    return f"""---
trigger: model_decision
description: {json.dumps(roadmap_desc, ensure_ascii=False)}
---
{MANAGED_MARKER}

Whenever a spec implementation under `{config.paths.specs_dir}` reaches a complete status ({complete_list}) or an architectural decision changes, update the spec frontmatter and regenerate `{config.paths.roadmap_file}` deterministically.

## Rules:
- Check off (`- [x]`) all completed acceptance criteria (`AC-*`) and task items in the spec before committing.
- For test-required kinds ({req_tests}), run `spechatch test run` / `spechatch_test_run` (in addition to canonical project checks) so linked JUnit test health is attributed before marking the spec complete.
- Never hand-edit generated Markdown tables in `{config.paths.roadmap_file}` — run `spechatch roadmap sync` (or `spechatch_roadmap_sync`) to keep both spec tables and the `## Architectural Decisions` ledger synchronized with SemVer versions, links, and timestamps.
"""


def _render_rule_incubator_lifecycle(config: ProjectConfig) -> str:
    human_gated = [
        name for name, defn in config.statuses.definitions.items() if defn.requires_human_approval
    ]
    human_list = ", ".join(f"`{s}`" for s in human_gated) or "none"
    return f"""---
trigger: always_on
---
{MANAGED_MARKER}

Follow the `spechatch` spec lifecycle for `{config.project}` (enforcement mode: `{config.mode}`).

## Rules:
- Prefer `spechatch_*` MCP tools over shell CLI commands whenever the MCP server is available — including lazy-loaded MCP servers invoked via `call_mcp_tool` — (especially `spechatch_new_spec`, `spechatch_clarify`, `spechatch_spec_lifecycle`, `spechatch_roadmap_sync`, `spechatch_test_run`, and `spechatch_version(action="bump", changelog=True)`) so Incubator sync works reliably even from sandboxed terminals, and never invent ad-hoc IDs or edit generated tables by hand.
- Always transition spec statuses via `spechatch_spec_lifecycle(action="transition", spec_id=..., status=...)` (or `spechatch transition <id> <status>`) — never hand-edit `status:` in frontmatter without syncing — so `{config.paths.roadmap_file}`, Incubator, and the Live Spec Board stay in sync in real time.
- Respect human approval checkpoints before transitioning specs into human-gated statuses ({human_list}).
- If a git merge creates duplicate spec IDs or `{config.paths.roadmap_file}` conflicts, run `spechatch resolve` instead of hand-editing; if a spec is flagged `needs_revalidation`, inspect upstream changes and run `spechatch revalidate <id>` once verified.
- Keep `spechatch.project.yml` as the single source of truth for paths, counters, statuses, and canonical commands.
"""


def _render_rule_gitflow(config: ProjectConfig) -> str:
    return f"""---
trigger: always_on
---
{MANAGED_MARKER}

Never make implementations directly on `main` or `develop` in `{config.project}`.

## Rules:
- Always branch out from `develop` using GitFlow naming (`feature/...`, `bugfix/...`, `hotfix/...`, `chore/...`).
- Keep commits atomic and formatted with Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`).
"""


def _render_rule_quality_gate(config: ProjectConfig) -> str:
    check_cmd, require_conf = _find_entrypoint_command(config, "check", "make check")
    confirm_line = (
        "- **Always ask the user for confirmation before executing** "
        f"`{check_cmd}` (do not run it automatically without confirmation)."
        if require_conf
        else f"- Run `{check_cmd}` before every commit."
    )
    return f"""---
trigger: always_on
---
{MANAGED_MARKER}

Always verify quality gates using `{check_cmd}` before creating a git commit in `{config.project}`.

## Rules:
{confirm_line}
- Ensure linting, type checking, and tests all pass with 0 issues before committing.
"""


def _render_rule_release(config: ProjectConfig) -> str:
    bump_cmd, _ = _find_entrypoint_command(config, "bump-version", "make bump-version")
    return f"""---
trigger: always_on
---
{MANAGED_MARKER}

Keep the application SemVer version synchronized across manifests before committing releases in `{config.project}`.

## Rules:
- Determine the SemVer bump (`patch`, `minor`, or `major`) and prefer `spechatch_version(action="bump", changelog=True)` via MCP when available (or run `{bump_cmd}`) before committing.
- If tests already passed after the final code/test edit, do not re-run the full test suite after a manifest/docs-only version bump — run `spechatch verify` instead.
- Stage all updated version manifests (e.g., `pyproject.toml`, `package.json`, `Cargo.toml`, lockfiles, `README.md`, `CHANGELOG.md`) together in the commit.
"""


def render_rule_pack(
    pack: str,
    config: ProjectConfig,
    *,
    locale: str | None = None,
    cwd: Path | None = None,
) -> dict[str, str]:
    """Render all rule files belonging to a named bundled or custom rule pack."""
    if not _safe_pack_name(pack):
        raise AgentSyncError(f"Invalid rule pack name '{pack}'.")
    if cwd is not None:
        _, custom_packs = discover_custom_packs(config, cwd)
        if pack in custom_packs:
            rendered_custom: dict[str, str] = {}
            for md_file in custom_packs[pack]:
                raw = md_file.read_text(encoding="utf-8")
                rendered_custom[md_file.name] = _ensure_managed_marker(
                    _substitute_pack_tokens(raw, config)
                )
            return rendered_custom
    if pack == "spechatch-core":
        return {
            "spechatch-spec-first.md": _render_rule_spec_first(config),
            "spechatch-roadmap.md": _render_rule_roadmap(config),
            "spechatch-incubator-lifecycle.md": _render_rule_incubator_lifecycle(config),
        }
    if pack == "gitflow":
        return {"spechatch-gitflow.md": _render_rule_gitflow(config)}
    if pack == "quality-gate":
        return {"spechatch-quality-gate.md": _render_rule_quality_gate(config)}
    if pack == "release":
        return {"spechatch-release.md": _render_rule_release(config)}
    if pack in _LOCALIZED_RULE_PACKS:
        active_locale = locale or config.locale
        bump_cmd, _ = _find_entrypoint_command(config, "bump-version", "make bump-version")
        check_cmd, _ = _find_entrypoint_command(config, "check", "make check")
        body = t(
            f"rule.{pack}.body",
            locale=active_locale,
            project=config.project,
            bump_cmd=bump_cmd,
            check_cmd=check_cmd,
        )
        content = f"""---
trigger: always_on
---
{MANAGED_MARKER}

{body}
"""
        filename = (
            "spechatch-always-bump-semver-version.md"
            if pack == "always-bump-semver"
            else f"spechatch-{pack}.md"
        )
        return {filename: content}

    available = ", ".join(AVAILABLE_RULE_PACKS)
    raise AgentSyncError(f"Unknown rule pack '{pack}'. Available packs: {available}")


def render_command_entrypoints_rule(config: ProjectConfig) -> str | None:
    """Render the always_on command-entrypoint enforcement rule, if configured."""
    if not config.commands.entrypoints:
        return None

    strict_directive = (
        "You **MUST** execute project tasks exclusively through the declared canonical entrypoint(s) below and NEVER invoke raw underlying commands directly."
        if config.commands.strict
        else "Prefer executing project tasks through the declared canonical entrypoint(s) below."
    )

    sections: list[str] = [
        "---",
        "trigger: always_on",
        "---",
        MANAGED_MARKER,
        "",
        f"Canonical command entrypoints for `{config.project}` (generated from `spechatch.project.yml`).",
        "",
        "## Rules:",
        f"- {strict_directive}",
        "- Inspect the entrypoint file before running a task; if a workflow is missing, propose adding a target rather than bypassing it.",
        "",
    ]

    for ep in config.commands.entrypoints:
        sections.append(f"### `{ep.name}` (`{ep.file}`)")
        if ep.forbid_raw:
            forbidden = ", ".join(f"`{cmd}`" for cmd in ep.forbid_raw)
            sections.append(f"- **Do not run raw:** {forbidden}")
        if ep.targets:
            for target_name, target_cfg in ep.targets.items():
                cmd = ep.invoke.replace("{target}", target_name)
                desc = f" — {target_cfg.description}" if target_cfg.description else ""
                confirm = (
                    " *(ask user for confirmation first)*"
                    if target_cfg.require_confirmation
                    else ""
                )
                sections.append(f"- `{cmd}`{desc}{confirm}")
        sections.append("")

    return "\n".join(sections)


def _compute_diff(old: str, new: str, path: Path) -> str:
    return "".join(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
    )


def _write_managed_file(
    path: Path,
    content: str,
    *,
    dry_run: bool,
    show_diff: bool,
    force: bool,
) -> SyncItemResult:
    if not path.exists():
        if not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
        diff = _compute_diff("", content, path) if show_diff else None
        return SyncItemResult(path=path, action="create", diff=diff)

    existing = path.read_text(encoding="utf-8")
    if existing == content:
        return SyncItemResult(path=path, action="unchanged")

    if MANAGED_MARKER not in existing and not force:
        return SyncItemResult(path=path, action="skipped_unmanaged")

    if not dry_run:
        path.write_text(content, encoding="utf-8", newline="\n")
    diff = _compute_diff(existing, content, path) if show_diff else None
    return SyncItemResult(path=path, action="update", diff=diff)


def _inspect_file_status(path: Path, expected: str) -> FileStatus:
    if not path.exists():
        return "missing"
    existing = path.read_text(encoding="utf-8")
    if existing == expected:
        return "synced"
    if MANAGED_MARKER not in existing:
        return "unmanaged"
    return "drifted"


def _strip_frontmatter_and_marker(markdown: str) -> str:
    """Remove leading YAML frontmatter and MANAGED_MARKER for consolidated docs."""
    body = markdown
    if body.startswith("---\n"):
        end_idx = body.find("\n---\n", 4)
        if end_idx != -1:
            body = body[end_idx + 5 :]
    lines = [line for line in body.splitlines() if line.strip() != MANAGED_MARKER]
    return "\n".join(lines).strip()


def _render_consolidated_instructions(
    config: ProjectConfig,
    projected_rules: dict[str, str],
    *,
    title: str,
) -> str:
    """Render a consolidated managed CLAUDE.md or AGENTS.md instruction document."""
    cmd_lines = "\n".join(_format_commands_block(config))
    lines: list[str] = [
        f"# {title} — `{config.project}`",
        "",
        MANAGED_MARKER,
        "",
        "## Spec-Driven Development Layout",
        "",
        f"- **Constitution:** `{config.paths.constitution_file}`",
        f"- **Specs Directory:** `{config.paths.specs_dir}`",
        f"- **Decisions Directory:** `{config.resolved_decisions_dir()}`",
        f"- **Lessons Directory:** `{config.resolved_lessons_dir()}`",
        f"- **Roadmap File:** `{config.paths.roadmap_file}`",
        f"- **Locale:** `{config.locale}`",
        f"- **Enforcement Mode:** `{config.mode}`",
        "",
        "## Canonical Project Commands",
        "",
        cmd_lines,
        "",
    ]

    for filename, raw_content in sorted(projected_rules.items()):
        heading = Path(filename).stem.replace("-", " ").replace("_", " ").title()
        cleaned = _strip_frontmatter_and_marker(raw_content)
        if not cleaned:
            continue
        lines.append(f"## Rule: {heading}")
        lines.append("")
        lines.append(cleaned)
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _render_copilot_instruction_file(raw_rule_md: str) -> str:
    """Render a `.github/instructions/<stem>.instructions.md` file with `applyTo: "**"`."""
    body = _strip_frontmatter_and_marker(raw_rule_md)
    return f'---\napplyTo: "**"\n---\n{MANAGED_MARKER}\n\n{body}\n'


def sync_skills(
    config: ProjectConfig,
    cwd: Path,
    *,
    dry_run: bool = False,
    show_diff: bool = False,
    force: bool = False,
) -> SyncReport:
    """Render and sync configured bundled skills into `.agents/skills/` and `.claude/skills/`."""
    report = SyncReport()
    # Validate all skill names even if targets are disabled.
    rendered: dict[str, str] = {
        skill_name: render_skill(skill_name, config, cwd=cwd) for skill_name in config.agents.skills
    }

    effective_dry_run = dry_run or show_diff
    skill_roots: list[Path] = []
    if "antigravity" in config.agents.targets:
        skill_roots.append(cwd / ".agents" / "skills")
    if "claude" in config.agents.targets:
        skill_roots.append(cwd / ".claude" / "skills")
    if "copilot" in config.agents.targets:
        skill_roots.append(cwd / ".github" / "skills")

    for root in skill_roots:
        for skill_name, content in rendered.items():
            target = root / skill_name / "SKILL.md"
            result = _write_managed_file(
                target,
                content,
                dry_run=effective_dry_run,
                show_diff=show_diff,
                force=force,
            )
            report.items.append(result)

    return report


GLOBAL_SKILL_TARGETS: dict[str, tuple[str, ...]] = {
    "antigravity": (".gemini", "config", "skills"),
    "claude": (".claude", "skills"),
    "cursor": (".cursor", "skills"),
    "codex": (".codex", "skills"),
}


def resolve_global_skill_roots(
    targets: tuple[str, ...] = ("auto",),
    *,
    home_dir: Path | None = None,
    target_dir: Path | None = None,
) -> list[Path]:
    """Resolve user-level global IDE skill directories for `install_global_skills()` (000158)."""
    if target_dir is not None:
        return [target_dir]

    home = home_dir if home_dir is not None else Path.home()
    normalized = [t.strip().lower() for t in targets if t and t.strip()]
    if not normalized:
        normalized = ["auto"]

    valid_names = ("auto", "all", *GLOBAL_SKILL_TARGETS.keys())
    unknown = [t for t in normalized if t not in valid_names]
    if unknown:
        raise AgentSyncError(
            f"Unknown global IDE target(s): {', '.join(unknown)}. "
            f"Supported: {', '.join(valid_names)}."
        )

    if "all" in normalized:
        return [home.joinpath(*parts) for parts in GLOBAL_SKILL_TARGETS.values()]

    roots: list[Path] = []
    if "auto" in normalized:
        for parts in GLOBAL_SKILL_TARGETS.values():
            ide_root = home.joinpath(*parts[:-1])
            if ide_root.is_dir():
                roots.append(home.joinpath(*parts))
        if not roots:
            roots.append(home.joinpath(*GLOBAL_SKILL_TARGETS["antigravity"]))

    for name in normalized:
        if name in GLOBAL_SKILL_TARGETS:
            candidate = home.joinpath(*GLOBAL_SKILL_TARGETS[name])
            if candidate not in roots:
                roots.append(candidate)

    return roots


def install_global_skills(
    names: list[str],
    *,
    targets: tuple[str, ...] = ("auto",),
    home_dir: Path | None = None,
    target_dir: Path | None = None,
    locale: str = "en-US",
    force: bool = False,
    dry_run: bool = False,
) -> SyncReport:
    """Install one or more bundled SpecHatch skills into user-level global IDE directories (000158)."""
    from spechatch.config import default_project_config

    clean_names = [n.strip() for n in names if n and n.strip()]
    if not clean_names:
        raise AgentSyncError("Specify at least one bundled skill name to install globally.")

    unknown = [n for n in clean_names if n not in AVAILABLE_SKILLS]
    if unknown:
        raise AgentSyncError(
            f"Unknown bundled skill(s): {', '.join(unknown)}. "
            f"Available skills: {', '.join(AVAILABLE_SKILLS)}"
        )

    config = default_project_config(project="your-project", locale=locale)
    rendered: dict[str, str] = {
        skill_name: render_skill(skill_name, config, locale=locale) for skill_name in clean_names
    }
    roots = resolve_global_skill_roots(targets, home_dir=home_dir, target_dir=target_dir)

    report = SyncReport()
    for root in roots:
        for skill_name, content in rendered.items():
            target = root / skill_name / "SKILL.md"
            report.items.append(
                _write_managed_file(
                    target,
                    content,
                    dry_run=dry_run,
                    show_diff=False,
                    force=force,
                )
            )
    return report


def _desired_managed_rules(config: ProjectConfig, cwd: Path | None = None) -> dict[str, str]:
    rules: dict[str, str] = {}
    for pack in config.agents.rule_packs:
        rules.update(render_rule_pack(pack, config, cwd=cwd))
    entrypoints_rule = render_command_entrypoints_rule(config)
    if entrypoints_rule is not None:
        rules["spechatch-command-entrypoints.md"] = entrypoints_rule
    return rules


def sync_rules(
    config: ProjectConfig,
    cwd: Path,
    *,
    dry_run: bool = False,
    show_diff: bool = False,
    force: bool = False,
) -> SyncReport:
    """Render and sync configured rule packs + command entrypoints, and mirror to Cursor."""
    report = SyncReport()
    desired_rules = _desired_managed_rules(config, cwd=cwd)
    effective_dry_run = dry_run or show_diff

    rules_dir = cwd / ".agents" / "rules"
    # Track in-memory rule contents so dry-run Cursor mirroring is exact.
    projected_rules: dict[str, str] = {}
    if rules_dir.is_dir():
        for existing_md in sorted(rules_dir.glob("*.md")):
            projected_rules[existing_md.name] = existing_md.read_text(encoding="utf-8")

    if "antigravity" in config.agents.targets:
        for filename, content in desired_rules.items():
            target = rules_dir / filename
            result = _write_managed_file(
                target,
                content,
                dry_run=effective_dry_run,
                show_diff=show_diff,
                force=force,
            )
            report.items.append(result)
            if result.action in ("create", "update", "unchanged"):
                projected_rules[filename] = content

    if "cursor" in config.agents.targets:
        cursor_dir = cwd / ".cursor" / "rules"
        desired_mdc_stems: set[str] = set()
        for md_name, md_content in sorted(projected_rules.items()):
            stem = Path(md_name).stem
            desired_mdc_stems.add(stem)
            mdc_path = cursor_dir / f"{stem}.mdc"
            if not mdc_path.exists():
                if not effective_dry_run:
                    cursor_dir.mkdir(parents=True, exist_ok=True)
                    mdc_path.write_text(md_content, encoding="utf-8", newline="\n")
                diff = _compute_diff("", md_content, mdc_path) if show_diff else None
                report.items.append(SyncItemResult(path=mdc_path, action="create", diff=diff))
            else:
                existing_mdc = mdc_path.read_text(encoding="utf-8")
                if existing_mdc == md_content:
                    report.items.append(SyncItemResult(path=mdc_path, action="unchanged"))
                else:
                    if not effective_dry_run:
                        mdc_path.write_text(md_content, encoding="utf-8", newline="\n")
                    diff = _compute_diff(existing_mdc, md_content, mdc_path) if show_diff else None
                    report.items.append(SyncItemResult(path=mdc_path, action="update", diff=diff))

        if cursor_dir.is_dir():
            for existing_mdc_path in sorted(cursor_dir.glob("*.mdc")):
                if existing_mdc_path.stem not in desired_mdc_stems:
                    old_text = existing_mdc_path.read_text(encoding="utf-8")
                    if not effective_dry_run:
                        existing_mdc_path.unlink()
                    diff = _compute_diff(old_text, "", existing_mdc_path) if show_diff else None
                    report.items.append(
                        SyncItemResult(path=existing_mdc_path, action="delete", diff=diff)
                    )

    if "claude" in config.agents.targets:
        claude_md = _render_consolidated_instructions(
            config, projected_rules, title="CLAUDE Instructions"
        )
        report.items.append(
            _write_managed_file(
                cwd / "CLAUDE.md",
                claude_md,
                dry_run=effective_dry_run,
                show_diff=show_diff,
                force=force,
            )
        )

    if "codex" in config.agents.targets:
        agents_md = _render_consolidated_instructions(
            config, projected_rules, title="AGENTS Instructions"
        )
        report.items.append(
            _write_managed_file(
                cwd / "AGENTS.md",
                agents_md,
                dry_run=effective_dry_run,
                show_diff=show_diff,
                force=force,
            )
        )

    if "copilot" in config.agents.targets:
        copilot_md = _render_consolidated_instructions(
            config, projected_rules, title="GitHub Copilot Instructions"
        )
        report.items.append(
            _write_managed_file(
                cwd / ".github" / "copilot-instructions.md",
                copilot_md,
                dry_run=effective_dry_run,
                show_diff=show_diff,
                force=force,
            )
        )
        instr_dir = cwd / ".github" / "instructions"
        desired_instr_names: set[str] = set()
        for md_name, md_content in sorted(projected_rules.items()):
            instr_name = f"{Path(md_name).stem}.instructions.md"
            desired_instr_names.add(instr_name)
            instr_content = _render_copilot_instruction_file(md_content)
            report.items.append(
                _write_managed_file(
                    instr_dir / instr_name,
                    instr_content,
                    dry_run=effective_dry_run,
                    show_diff=show_diff,
                    force=force,
                )
            )
        if instr_dir.is_dir():
            for existing_instr in sorted(instr_dir.glob("*.instructions.md")):
                if existing_instr.name not in desired_instr_names:
                    old_text = existing_instr.read_text(encoding="utf-8")
                    if MANAGED_MARKER not in old_text and not force:
                        continue
                    if not effective_dry_run:
                        existing_instr.unlink()
                    diff = _compute_diff(old_text, "", existing_instr) if show_diff else None
                    report.items.append(
                        SyncItemResult(path=existing_instr, action="delete", diff=diff)
                    )

    return report


def list_skills(config: ProjectConfig, cwd: Path) -> list[AgentAssetStatus]:
    """Inspect status of all configured bundled skills across enabled targets."""
    statuses: list[AgentAssetStatus] = []
    roots: list[Path] = []
    if "antigravity" in config.agents.targets or not config.agents.targets:
        roots.append(cwd / ".agents" / "skills")
    if "claude" in config.agents.targets:
        roots.append(cwd / ".claude" / "skills")
    if "copilot" in config.agents.targets:
        roots.append(cwd / ".github" / "skills")

    for root in roots:
        for skill_name in config.agents.skills:
            expected = render_skill(skill_name, config, cwd=cwd)
            path = root / skill_name / "SKILL.md"
            statuses.append(
                AgentAssetStatus(
                    name=skill_name,
                    kind="skill",
                    path=path,
                    status=_inspect_file_status(path, expected),
                )
            )
    return statuses


def list_rules(config: ProjectConfig, cwd: Path) -> list[AgentAssetStatus]:
    """Inspect status of all configured managed rules across enabled targets."""
    desired = _desired_managed_rules(config, cwd=cwd)
    statuses: list[AgentAssetStatus] = []

    rules_dir = cwd / ".agents" / "rules"
    projected_rules: dict[str, str] = {}
    if rules_dir.is_dir():
        for existing_md in sorted(rules_dir.glob("*.md")):
            projected_rules[existing_md.name] = existing_md.read_text(encoding="utf-8")
    for filename, expected in desired.items():
        projected_rules[filename] = expected
        if "antigravity" in config.agents.targets or not config.agents.targets:
            path = rules_dir / filename
            statuses.append(
                AgentAssetStatus(
                    name=filename,
                    kind="rule",
                    path=path,
                    status=_inspect_file_status(path, expected),
                )
            )

    if "claude" in config.agents.targets:
        claude_path = cwd / "CLAUDE.md"
        claude_expected = _render_consolidated_instructions(
            config, projected_rules, title="CLAUDE Instructions"
        )
        statuses.append(
            AgentAssetStatus(
                name="CLAUDE.md",
                kind="rule",
                path=claude_path,
                status=_inspect_file_status(claude_path, claude_expected),
            )
        )

    if "codex" in config.agents.targets:
        agents_path = cwd / "AGENTS.md"
        agents_expected = _render_consolidated_instructions(
            config, projected_rules, title="AGENTS Instructions"
        )
        statuses.append(
            AgentAssetStatus(
                name="AGENTS.md",
                kind="rule",
                path=agents_path,
                status=_inspect_file_status(agents_path, agents_expected),
            )
        )

    if "copilot" in config.agents.targets:
        copilot_path = cwd / ".github" / "copilot-instructions.md"
        copilot_expected = _render_consolidated_instructions(
            config, projected_rules, title="GitHub Copilot Instructions"
        )
        statuses.append(
            AgentAssetStatus(
                name=".github/copilot-instructions.md",
                kind="rule",
                path=copilot_path,
                status=_inspect_file_status(copilot_path, copilot_expected),
            )
        )
        instr_dir = cwd / ".github" / "instructions"
        for md_name, md_content in sorted(projected_rules.items()):
            instr_name = f"{Path(md_name).stem}.instructions.md"
            instr_path = instr_dir / instr_name
            instr_expected = _render_copilot_instruction_file(md_content)
            statuses.append(
                AgentAssetStatus(
                    name=f".github/instructions/{instr_name}",
                    kind="rule",
                    path=instr_path,
                    status=_inspect_file_status(instr_path, instr_expected),
                )
            )

    return statuses


def list_catalog(
    *,
    kind_filter: Literal["all", "skill", "rule_pack"] = "all",
    tier_filter: CatalogTier | None = None,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> list[CatalogEntry]:
    """Return catalog entries (built-in + optional custom packs) filtered by kind and tier."""
    entries: list[CatalogEntry] = []
    custom_skills: dict[str, Path] = {}
    custom_packs: dict[str, list[Path]] = {}
    if config is not None and cwd is not None:
        custom_skills, custom_packs = discover_custom_packs(config, cwd)

    if kind_filter in ("all", "skill"):
        for entry in SKILL_CATALOG:
            if entry.name not in custom_skills:
                entries.append(entry)
        for name, skill_path in sorted(custom_skills.items()):
            raw = skill_path.read_text(encoding="utf-8")
            summary = _extract_frontmatter_summary(raw, f"Custom skill ({skill_path.parent.name})")
            entries.append(CatalogEntry(name=name, kind="skill", tier="custom", summary=summary))

    if kind_filter in ("all", "rule_pack"):
        for entry in RULE_PACK_CATALOG:
            if entry.name not in custom_packs:
                entries.append(entry)
        for name, md_files in sorted(custom_packs.items()):
            first_raw = md_files[0].read_text(encoding="utf-8")
            fallback = f"Custom rule pack ({len(md_files)} file(s))"
            summary = _extract_frontmatter_summary(first_raw, fallback)
            entries.append(
                CatalogEntry(name=name, kind="rule_pack", tier="custom", summary=summary)
            )

    if tier_filter is not None:
        entries = [e for e in entries if e.tier == tier_filter]
    return entries


def add_agent_packs(
    config_path: Path,
    names: list[str],
    *,
    kind_filter: Literal["all", "skill", "rule_pack"] = "all",
    cwd: Path | None = None,
) -> tuple[ProjectConfig, list[str], list[str]]:
    """Add bundled or custom skills/rule packs to `spechatch.project.yml` idempotently.

    Returns `(updated_config, added_names, already_present_names)`.
    """
    config = load_project_config(config_path)
    effective_cwd = cwd or config_path.parent
    custom_skills, custom_packs = discover_custom_packs(config, effective_cwd)
    all_skills = set(AVAILABLE_SKILLS) | set(custom_skills.keys())
    all_packs = set(AVAILABLE_RULE_PACKS) | set(custom_packs.keys())

    added: list[str] = []
    already: list[str] = []

    for raw_name in names:
        name = raw_name.strip()
        if not name:
            continue
        is_skill = name in all_skills
        is_pack = name in all_packs

        if kind_filter == "skill" and not is_skill:
            raise AgentSyncError(
                f"Unknown skill '{name}'. Available skills: {', '.join(sorted(all_skills))}"
            )
        if kind_filter == "rule_pack" and not is_pack:
            raise AgentSyncError(
                f"Unknown rule pack '{name}'. Available rule packs: {', '.join(sorted(all_packs))}"
            )
        if not is_skill and not is_pack:
            raise AgentSyncError(
                f"Unknown skill or rule pack '{name}'. Run 'spechatch agents catalog' to see available packs."
            )

        if is_skill and kind_filter in ("all", "skill"):
            if name in config.agents.skills:
                already.append(name)
            else:
                config.agents.skills.append(name)
                added.append(name)
        elif is_pack and kind_filter in ("all", "rule_pack"):
            if name in config.agents.rule_packs:
                already.append(name)
            else:
                config.agents.rule_packs.append(name)
                added.append(name)

    if added:
        config_path.write_text(render_project_config_yaml(config), encoding="utf-8", newline="\n")
    return config, added, already


def remove_agent_packs(
    config_path: Path,
    names: list[str],
    *,
    kind_filter: Literal["all", "skill", "rule_pack"] = "all",
    cwd: Path | None = None,
) -> tuple[ProjectConfig, list[str], list[str]]:
    """Remove bundled or custom skills/rule packs from `spechatch.project.yml`.

    Returns `(updated_config, removed_names, not_enabled_names)`.
    """
    config = load_project_config(config_path)
    effective_cwd = cwd or config_path.parent
    custom_skills, custom_packs = discover_custom_packs(config, effective_cwd)
    all_skills = set(AVAILABLE_SKILLS) | set(custom_skills.keys())
    all_packs = set(AVAILABLE_RULE_PACKS) | set(custom_packs.keys())

    removed: list[str] = []
    not_enabled: list[str] = []

    for raw_name in names:
        name = raw_name.strip()
        if not name:
            continue
        is_skill = name in all_skills
        is_pack = name in all_packs

        if kind_filter == "skill" and not is_skill and name not in config.agents.skills:
            raise AgentSyncError(
                f"Unknown skill '{name}'. Available skills: {', '.join(sorted(all_skills))}"
            )
        if kind_filter == "rule_pack" and not is_pack and name not in config.agents.rule_packs:
            raise AgentSyncError(
                f"Unknown rule pack '{name}'. Available rule packs: {', '.join(sorted(all_packs))}"
            )
        if (
            not is_skill
            and not is_pack
            and name not in config.agents.skills
            and name not in config.agents.rule_packs
        ):
            raise AgentSyncError(
                f"Unknown skill or rule pack '{name}'. Run 'spechatch agents catalog' to see available packs."
            )

        did_remove = False
        if kind_filter in ("all", "skill") and name in config.agents.skills:
            config.agents.skills = [s for s in config.agents.skills if s != name]
            did_remove = True
        if kind_filter in ("all", "rule_pack") and name in config.agents.rule_packs:
            config.agents.rule_packs = [p for p in config.agents.rule_packs if p != name]
            did_remove = True

        if did_remove:
            removed.append(name)
        else:
            not_enabled.append(name)

    if removed:
        config_path.write_text(render_project_config_yaml(config), encoding="utf-8", newline="\n")
    return config, removed, not_enabled
