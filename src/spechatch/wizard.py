"""Interactive 0-to-hero setup wizard and pluggable prompter for `spechatch setup`."""

from __future__ import annotations

import getpass
import importlib.util
import json
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, TextIO

from pydantic import BaseModel, Field

from spechatch.agent_compiler import (
    compile_and_sync_agents,
    import_agent_sources,
)
from spechatch.agents import (
    AgentSyncError,
    sync_rules,
    sync_skills,
)
from spechatch.blueprint import create_blueprint
from spechatch.ci_init import DEFAULT_WORKFLOW_REL_PATH, CIInitError, write_ci_workflow
from spechatch.config import (
    ProjectConfig,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.constitution import render_constitution_markdown
from spechatch.doctor import run_doctor
from spechatch.hooks import install_git_hooks
from spechatch.i18n import normalize_locale
from spechatch.justfile_gen import JustfileGenError, create_justfile
from spechatch.makefile_gen import MakefileGenError, create_makefile
from spechatch.roadmap import sync_roadmap
from spechatch.sandbox import SANDBOX_ADAPTERS, compile_sandbox_policies
from spechatch.scanner import build_config_from_scan, scan_repository
from spechatch.secrets import local_secrets_path, put_secret
from spechatch.specs import slugify
from spechatch.wizard_steps import (
    WIZARD_IDE_TARGETS,
    WIZARD_LOCALES,
    WIZARD_MODES,
    wizard_optional_pack_options,
    wizard_optional_rule_pack_names,
    wizard_optional_skill_names,
)

_LOCALE_OPTIONS: tuple[tuple[str, str], ...] = WIZARD_LOCALES

_MODE_OPTIONS: tuple[tuple[str, str], ...] = WIZARD_MODES

_IDE_OPTIONS: tuple[tuple[str, str], ...] = WIZARD_IDE_TARGETS

_SANDBOX_TARGET_OPTIONS: tuple[tuple[str, str], ...] = tuple(
    (target, target) for target in SANDBOX_ADAPTERS
)

_MCP_PROFILE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("full", "full (all 11 MCP tools — recommended for local IDE workflows)"),
    ("core", "core (5 essential read/clarify/verify tools — least-privilege)"),
)

_SHORTCUT_FORMAT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("makefile", "Makefile (managed sh-* GNU Make shortcuts)"),
    ("justfile", "justfile (cross-platform sh-* Just recipes)"),
    ("both", "Both Makefile and justfile"),
)

_EXISTING_SHORTCUT_ACTION_OPTIONS: tuple[tuple[str, str], ...] = (
    ("append", "append (add/update managed sh-* block — preserves existing targets)"),
    ("overwrite", "overwrite (replace entire file)"),
    ("skip", "skip (leave existing file untouched)"),
)

_OPTIONAL_PACK_OPTIONS: tuple[tuple[str, str], ...] = wizard_optional_pack_options()

_OPTIONAL_SKILL_NAMES: frozenset[str] = wizard_optional_skill_names()
_OPTIONAL_RULE_PACK_NAMES: frozenset[str] = wizard_optional_rule_pack_names()

_DEFAULT_LOCAL_INCUBATOR_URL = "http://127.0.0.1:8787"


class WizardPrompter(Protocol):
    """Pluggable prompt backend interface (stdlib ANSI now, optional TUI later)."""

    def text(self, prompt: str, *, default: str = "") -> str: ...

    def secret(self, prompt: str, *, default: str = "") -> str: ...

    def confirm(self, prompt: str, *, default: bool = False) -> bool: ...

    def select(
        self,
        prompt: str,
        options: Sequence[tuple[str, str]],
        *,
        default: str | None = None,
    ) -> str: ...

    def multi_select(
        self,
        prompt: str,
        options: Sequence[tuple[str, str]],
        *,
        defaults: Sequence[str] = (),
    ) -> list[str]: ...


class DefaultsPrompter:
    """Non-interactive prompter returning defaults immediately (used for `--yes`)."""

    def text(self, prompt: str, *, default: str = "") -> str:
        return default

    def secret(self, prompt: str, *, default: str = "") -> str:
        return default

    def confirm(self, prompt: str, *, default: bool = False) -> bool:
        return default

    def select(
        self,
        prompt: str,
        options: Sequence[tuple[str, str]],
        *,
        default: str | None = None,
    ) -> str:
        if default is not None:
            return default
        return options[0][0] if options else ""

    def multi_select(
        self,
        prompt: str,
        options: Sequence[tuple[str, str]],
        *,
        defaults: Sequence[str] = (),
    ) -> list[str]:
        valid = {key for key, _ in options}
        return [item for item in defaults if item in valid]


class StdlibAnsiPrompter:
    """Zero-dependency pure-stdlib ANSI prompter with injectable I/O streams."""

    def __init__(
        self,
        *,
        input_stream: TextIO | None = None,
        output_stream: TextIO | None = None,
        use_color: bool | None = None,
    ) -> None:
        self._in = input_stream if input_stream is not None else sys.stdin
        self._out = output_stream if output_stream is not None else sys.stdout
        if use_color is None:
            is_tty = bool(getattr(self._out, "isatty", lambda: False)())
            self._color = is_tty and os.environ.get("NO_COLOR") is None
        else:
            self._color = use_color

    def _style(self, text: str, code: str) -> str:
        if not self._color:
            return text
        return f"\033[{code}m{text}\033[0m"

    def _write(self, text: str) -> None:
        self._out.write(text)
        self._out.flush()

    def _readline(self, prompt: str) -> str:
        self._write(prompt)
        line = self._in.readline()
        if line == "":
            raise EOFError("End of input stream")
        return line.rstrip("\r\n")

    def text(self, prompt: str, *, default: str = "") -> str:
        hint = f" [{default}]" if default else ""
        raw = self._readline(f"{self._style('?', '36;1')} {prompt}{hint}: ").strip()
        return raw if raw else default

    def secret(self, prompt: str, *, default: str = "") -> str:
        if self._in is sys.stdin and bool(getattr(sys.stdin, "isatty", lambda: False)()):
            raw = getpass.getpass(f"? {prompt}: ").strip()
            return raw if raw else default
        raw = self._readline(f"{self._style('?', '36;1')} {prompt}: ").strip()
        return raw if raw else default

    def confirm(self, prompt: str, *, default: bool = False) -> bool:
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            raw = self._readline(f"{self._style('?', '36;1')} {prompt} {hint}: ").strip().lower()
            if not raw:
                return default
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            self._write("  Please enter 'y' or 'n'.\n")

    def select(
        self,
        prompt: str,
        options: Sequence[tuple[str, str]],
        *,
        default: str | None = None,
    ) -> str:
        if not options:
            return default or ""
        default_idx = 1
        for idx, (key, _) in enumerate(options, start=1):
            if default is not None and key == default:
                default_idx = idx
                break
        self._write(f"{self._style('?', '36;1')} {prompt}\n")
        for idx, (_key, label) in enumerate(options, start=1):
            marker = "*" if idx == default_idx else " "
            self._write(f"  {marker} {idx}) {label}\n")
        while True:
            raw = self._readline(f"  Select number [default {default_idx}]: ").strip()
            if not raw:
                return options[default_idx - 1][0]
            if raw.isdigit():
                choice_num = int(raw)
                if 1 <= choice_num <= len(options):
                    return options[choice_num - 1][0]
            for key, _ in options:
                if raw.lower() == key.lower():
                    return key
            self._write(f"  Please enter a number between 1 and {len(options)}.\n")

    def multi_select(
        self,
        prompt: str,
        options: Sequence[tuple[str, str]],
        *,
        defaults: Sequence[str] = (),
    ) -> list[str]:
        if not options:
            return []
        default_set = set(defaults)
        default_nums = [
            str(idx) for idx, (key, _) in enumerate(options, start=1) if key in default_set
        ]
        self._write(f"{self._style('?', '36;1')} {prompt}\n")
        for idx, (key, label) in enumerate(options, start=1):
            box = "[x]" if key in default_set else "[ ]"
            self._write(f"  {box} {idx}) {label}\n")
        default_hint = ",".join(default_nums) if default_nums else "none"
        while True:
            raw = self._readline(
                f"  Enter comma-separated numbers, 'all', or 'none' [{default_hint}]: "
            ).strip()
            if not raw:
                return [key for key, _ in options if key in default_set]
            lowered = raw.lower()
            if lowered == "none":
                return []
            if lowered == "all":
                return [key for key, _ in options]
            tokens = [tok.strip() for tok in raw.split(",") if tok.strip()]
            selected: list[str] = []
            valid_parse = True
            for tok in tokens:
                if tok.isdigit():
                    num = int(tok)
                    if 1 <= num <= len(options):
                        key = options[num - 1][0]
                        if key not in selected:
                            selected.append(key)
                        continue
                matched = next((k for k, _ in options if k.lower() == tok.lower()), None)
                if matched is not None:
                    if matched not in selected:
                        selected.append(matched)
                    continue
                valid_parse = False
                break
            if valid_parse:
                return selected
            self._write(
                f"  Invalid selection '{raw}'. Enter numbers 1-{len(options)}, 'all', or 'none'.\n"
            )


class WizardAction(BaseModel):
    """Single action performed or planned by `run_setup_wizard`."""

    step: int
    action: str
    detail: str
    applied: bool = True


class WizardResult(BaseModel):
    """Structured outcome returned by `run_setup_wizard`."""

    project: str
    dry_run: bool
    config_path: str
    actions: list[WizardAction] = Field(default_factory=list)
    mcp_snippet: str = ""
    doctor_passed: bool | None = None
    doctor_errors: int = 0
    doctor_warnings: int = 0
    brownfield_candidates_found: int = 0
    hatched_specs_count: int = 0


def render_mcp_snippet(profile: str = "full") -> str:
    """Render a copy-paste MCP server JSON snippet for `spechatch mcp`."""
    args = ["mcp", "--profile", "core"] if profile == "core" else ["mcp"]
    payload = {
        "mcpServers": {
            "spechatch": {
                "command": "spechatch",
                "args": args,
            }
        }
    }
    return json.dumps(payload, indent=2)


def _incubator_extra_installed() -> bool:
    return (
        importlib.util.find_spec("sqlmodel") is not None
        and importlib.util.find_spec("argon2") is not None
    )


def _incubator_already_reachable(url: str) -> bool:
    """Return True if a SpecHatch Incubator responds to `/health` at `url`."""
    from spechatch.client import IncubatorClient, IncubatorClientError

    try:
        IncubatorClient(base_url=url, timeout=1.5).health()
        return True
    except IncubatorClientError:
        return False


def _has_brownfield_ide_files(cwd: Path) -> bool:
    candidates = (
        cwd / ".cursor" / "rules",
        cwd / "CLAUDE.md",
        cwd / "AGENTS.md",
        cwd / ".github" / "copilot-instructions.md",
        cwd / ".windsurfrules",
        cwd / ".clinerules",
    )
    return any(path.exists() for path in candidates)


def _bootstrap_incubator_superuser(
    *,
    database_url: str,
    username: str,
    password: str,
) -> tuple[str, str | None]:
    """Run migrations and idempotently create the initial Incubator superuser + API key.

    Returns ``(status, raw_api_key_or_none)`` where status is ``"created"`` or ``"exists"``.
    """
    from sqlmodel import Session, select

    from spechatch.incubator.crypto import generate_api_key, hash_password, new_id
    from spechatch.incubator.database import get_db_engine, run_migrations
    from spechatch.incubator.dependencies import record_auth_audit_event
    from spechatch.incubator.models import ApiKey, User
    from spechatch.incubator.permissions import ROLE_SUPERUSER

    run_migrations("head", database_url=database_url)
    engine = get_db_engine(database_url)
    with Session(engine) as session:
        existing_super = session.exec(select(User).where(User.role == ROLE_SUPERUSER)).first()
        if existing_super is not None:
            return ("exists", None)

        now = datetime.now(UTC)
        user_id = new_id("usr")
        user = User(
            id=user_id,
            username=username,
            full_name=username,
            password_hash=hash_password(password),
            role=ROLE_SUPERUSER,
            is_active=True,
            created_at=now,
        )
        session.add(user)
        raw_key, key_prefix, key_hash = generate_api_key()
        api_key = ApiKey(
            id=new_id("key"),
            user_id=user_id,
            name="wizard-bootstrap-superuser-key",
            key_prefix=key_prefix,
            key_hash=key_hash,
            actor_type="human",
            created_at=now,
        )
        session.add(api_key)
        session.commit()
        record_auth_audit_event(
            session,
            actor_id="cli:wizard",
            actor_role=ROLE_SUPERUSER,
            auth_method="db_cli",
            action="admin.init",
            resource=f"user:{username}",
        )
        return ("created", raw_key)


def run_setup_wizard(
    cwd: Path,
    *,
    prompter: WizardPrompter,
    dry_run: bool = False,
    yes: bool = False,
    lang: str | None = None,
    global_env: Path | None = None,
    output: TextIO | None = None,
) -> WizardResult:
    """Execute the 7-step idempotent `spechatch setup wizard` flow."""
    out = output if output is not None else sys.stdout
    resolved_cwd = cwd.resolve()

    def _emit(line: str = "") -> None:
        out.write(line + "\n")
        out.flush()

    mode_tag = " [DRY RUN]" if dry_run else ""
    _emit(f"\nSpecHatch Setup Wizard{mode_tag}")
    _emit("=" * (22 + len(mode_tag)))

    actions: list[WizardAction] = []
    config_path = resolved_cwd / "spechatch.project.yml"

    # ── Step 1: Repo Scan & Project Config ───────────────────────────────────
    _emit("\n[1/7] Repository Scan & Project Config")
    scan = scan_repository(resolved_cwd)
    langs_str = ", ".join(scan.languages) if scan.languages else "none detected"
    runners_str = (
        ", ".join(scan.detected_runners.keys()) if scan.detected_runners else "none detected"
    )
    _emit(f"  Detected languages: {langs_str}")
    _emit(f"  Detected test runners: {runners_str}")

    existing_config: ProjectConfig | None = None
    if config_path.is_file():
        existing_config = load_project_config(config_path)
        _emit(f"  Found existing spechatch.project.yml (project={existing_config.project}).")

    if existing_config is not None:
        config = existing_config.model_copy(deep=True)
        reconfigure = prompter.confirm(
            "Keep existing spechatch.project.yml settings?",
            default=True,
        )
        if not reconfigure:
            project_name = prompter.text("Project name", default=config.project)
            chosen_locale = normalize_locale(
                lang
                if lang
                else prompter.select(
                    "Template & roadmap locale", _LOCALE_OPTIONS, default=config.locale
                )
            )
            chosen_mode = prompter.select("Enforcement mode", _MODE_OPTIONS, default=config.mode)
            config.project = project_name
            config.locale = chosen_locale
            config.mode = chosen_mode  # type: ignore[assignment]
            config_changed = True
        else:
            if lang:
                config.locale = normalize_locale(lang)
                config_changed = True
            else:
                config_changed = False
    else:
        scanned_cfg = build_config_from_scan(scan, auto_packs=False)
        project_name = prompter.text("Project name", default=scanned_cfg.project)
        chosen_locale = normalize_locale(
            lang
            if lang
            else prompter.select(
                "Template & roadmap locale", _LOCALE_OPTIONS, default=scanned_cfg.locale
            )
        )
        chosen_mode = prompter.select("Enforcement mode", _MODE_OPTIONS, default=scanned_cfg.mode)
        config = scanned_cfg
        config.project = project_name
        config.locale = chosen_locale
        config.mode = chosen_mode  # type: ignore[assignment]
        config_changed = True

    # ── Step 2: Project Constitution & Architecture Blueprint ───────────────
    _emit("\n[2/7] Project Constitution & Architecture Blueprint")
    constitution_path = resolved_cwd / config.paths.constitution_file
    write_constitution = False
    if constitution_path.is_file():
        _emit(f"  Found existing {config.paths.constitution_file}.")
        write_constitution = prompter.confirm(
            f"Overwrite existing {config.paths.constitution_file} from scan?",
            default=False,
        )
    else:
        write_constitution = prompter.confirm(
            f"Generate {config.paths.constitution_file} from repository scan?",
            default=True,
        )

    scaffold_blueprint = prompter.confirm(
        "Scaffold an Architecture Blueprint Markdown document?",
        default=False,
    )
    blueprint_name: str | None = None
    blueprint_output: str | None = None
    blueprint_overwrite = False
    if scaffold_blueprint:
        entered_bp_name = prompter.text("Blueprint name", default=config.project).strip()
        blueprint_name = entered_bp_name or config.project
        default_bp_out = f"{slugify(blueprint_name)}-blueprint.md"
        entered_bp_out = prompter.text("Blueprint output path", default=default_bp_out).strip()
        blueprint_output = entered_bp_out or default_bp_out
        bp_target = (
            Path(blueprint_output)
            if Path(blueprint_output).is_absolute()
            else (resolved_cwd / blueprint_output)
        )
        if bp_target.exists():
            _emit(f"  Found existing {blueprint_output}.")
            blueprint_overwrite = prompter.confirm(
                f"Overwrite existing {blueprint_output}?",
                default=False,
            )
            if not blueprint_overwrite:
                scaffold_blueprint = False

    # ── Step 3: AI IDEs, Compiler & Brownfield Import ────────────────────────
    _emit("\n[3/7] AI IDEs & Universal Agent Compiler")
    default_targets = (
        list(config.agents.targets) if config.agents.targets else ["antigravity", "cursor"]
    )
    selected_targets = prompter.multi_select(
        "Select your AI coding agent / IDE targets:",
        _IDE_OPTIONS,
        defaults=default_targets,
    )
    if selected_targets and selected_targets != config.agents.targets:
        config.agents.targets = selected_targets
        config_changed = True

    compiler_targets_beyond_legacy = any(
        t in {"windsurf", "cline", "roo", "continue"} for t in config.agents.targets
    )
    enable_compiler = prompter.confirm(
        "Enable Universal Agent Compiler (.spechatch/agents/ canonical source)?",
        default=config.agents.compiler.enabled or compiler_targets_beyond_legacy,
    )
    if enable_compiler != config.agents.compiler.enabled:
        config.agents.compiler.enabled = enable_compiler
        config_changed = True

    if config.agents.compiler.enabled:
        gitignore_targets = prompter.confirm(
            "Git-ignore compiled IDE target outputs (local-compile mode)?",
            default=config.agents.compiler.gitignore_targets,
        )
        if gitignore_targets != config.agents.compiler.gitignore_targets:
            config.agents.compiler.gitignore_targets = gitignore_targets
            config_changed = True

    run_brownfield_import = False
    if config.agents.compiler.enabled and _has_brownfield_ide_files(resolved_cwd):
        run_brownfield_import = prompter.confirm(
            "Existing IDE rules detected. Import them into canonical .spechatch/agents/?",
            default=False,
        )

    # ── Step 4: Optional Skills & Rule Packs + Sync ──────────────────────────
    _emit("\n[4/7] Optional Skills & Rule Packs")
    current_optional = [
        p
        for p in (*config.agents.rule_packs, *config.agents.skills)
        if p in _OPTIONAL_RULE_PACK_NAMES or p in _OPTIONAL_SKILL_NAMES
    ]
    selected_optional = prompter.multi_select(
        "Select optional methodology / tooling packs to enable (core packs are always included):",
        _OPTIONAL_PACK_OPTIONS,
        defaults=current_optional,
    )
    core_skills = [s for s in config.agents.skills if s not in _OPTIONAL_SKILL_NAMES]
    core_rule_packs = [r for r in config.agents.rule_packs if r not in _OPTIONAL_RULE_PACK_NAMES]
    new_skills = core_skills + [p for p in selected_optional if p in _OPTIONAL_SKILL_NAMES]
    new_rule_packs = core_rule_packs + [
        p for p in selected_optional if p in _OPTIONAL_RULE_PACK_NAMES
    ]
    if new_skills != config.agents.skills or new_rule_packs != config.agents.rule_packs:
        config.agents.skills = new_skills
        config.agents.rule_packs = new_rule_packs
        config_changed = True

    # Apply config + constitution + agent sync (or record dry-run plans)
    if config_changed or not config_path.is_file():
        action_name = "create_config" if not config_path.is_file() else "update_config"
        if not dry_run:
            config_path.write_text(
                render_project_config_yaml(config), encoding="utf-8", newline="\n"
            )
        actions.append(
            WizardAction(
                step=1,
                action=action_name,
                detail="spechatch.project.yml",
                applied=not dry_run,
            )
        )
    else:
        actions.append(
            WizardAction(
                step=1,
                action="keep_config",
                detail="spechatch.project.yml (unchanged)",
                applied=not dry_run,
            )
        )

    if write_constitution:
        if not dry_run:
            constitution_path.parent.mkdir(parents=True, exist_ok=True)
            constitution_md = render_constitution_markdown(config, scan, cwd=resolved_cwd)
            constitution_path.write_text(constitution_md, encoding="utf-8", newline="\n")
        actions.append(
            WizardAction(
                step=2,
                action="write_constitution",
                detail=config.paths.constitution_file,
                applied=not dry_run,
            )
        )

    if scaffold_blueprint and blueprint_name and blueprint_output:
        if not dry_run:
            bp_written = create_blueprint(
                resolved_cwd,
                name=blueprint_name,
                output_path=blueprint_output,
                project_name=config.project,
                templates_dir=config.paths.templates_dir,
                force=blueprint_overwrite,
                locale=config.locale,
            )
            try:
                bp_detail = bp_written.resolve().relative_to(resolved_cwd).as_posix()
            except ValueError:
                bp_detail = bp_written.as_posix()
        else:
            bp_detail = blueprint_output
        actions.append(
            WizardAction(
                step=2,
                action="create_blueprint",
                detail=bp_detail,
                applied=not dry_run,
            )
        )

    roadmap_path = resolved_cwd / config.paths.roadmap_file
    if not roadmap_path.is_file():
        if not dry_run:
            sync_roadmap(config, resolved_cwd, dry_run=False)
        actions.append(
            WizardAction(
                step=2,
                action="sync_roadmap",
                detail=config.paths.roadmap_file,
                applied=not dry_run,
            )
        )

    if run_brownfield_import:
        if dry_run:
            actions.append(
                WizardAction(
                    step=3,
                    action="import_brownfield",
                    detail=f"Import IDE rules into {config.agents.compiler.source_dir}",
                    applied=False,
                )
            )
        else:
            imp_report = import_agent_sources(config, resolved_cwd, source="auto", dry_run=False)
            imported_cnt = sum(
                1 for item in imp_report.items if item.action in ("create", "update")
            )
            actions.append(
                WizardAction(
                    step=3,
                    action="import_brownfield",
                    detail=f"Imported {imported_cnt} rule/skill file(s) into {config.agents.compiler.source_dir}",
                    applied=True,
                )
            )

    if dry_run:
        actions.append(
            WizardAction(
                step=4,
                action="sync_agents",
                detail=f"Sync skills & rules for targets: {', '.join(config.agents.targets)}",
                applied=False,
            )
        )
    else:
        try:
            if config.agents.compiler.enabled:
                sync_report = compile_and_sync_agents(
                    config, resolved_cwd, dry_run=False, global_env=global_env
                )
                changed = sum(
                    1 for item in sync_report.items if item.action in ("create", "update")
                )
                actions.append(
                    WizardAction(
                        step=4,
                        action="sync_agents",
                        detail=f"Compiled & synced {len(sync_report.items)} agent file(s) ({changed} updated)",
                        applied=True,
                    )
                )
            else:
                sk_rep = sync_skills(config, resolved_cwd, dry_run=False)
                rl_rep = sync_rules(config, resolved_cwd, dry_run=False)
                total_items = len(sk_rep.items) + len(rl_rep.items)
                actions.append(
                    WizardAction(
                        step=4,
                        action="sync_agents",
                        detail=f"Synced {total_items} managed skill/rule file(s)",
                        applied=True,
                    )
                )
        except AgentSyncError as exc:
            actions.append(
                WizardAction(
                    step=4,
                    action="sync_agents_warning",
                    detail=str(exc),
                    applied=False,
                )
            )

    # ── Step 5: Guardrails & MCP Config ──────────────────────────────────────
    _emit("\n[5/7] Local Guardrails & MCP Configuration")
    git_dir = resolved_cwd / ".git"
    if git_dir.exists():
        install_hooks = prompter.confirm(
            "Install managed Git pre-commit hook (runs 'spechatch verify --staged')?",
            default=False,
        )
        if install_hooks:
            if dry_run:
                actions.append(
                    WizardAction(
                        step=5,
                        action="install_git_hooks",
                        detail=".git/hooks/pre-commit",
                        applied=False,
                    )
                )
            else:
                hook_path, hook_status = install_git_hooks(resolved_cwd)
                actions.append(
                    WizardAction(
                        step=5,
                        action="install_git_hooks",
                        detail=f"{hook_path.relative_to(resolved_cwd)} ({hook_status})",
                        applied=True,
                    )
                )
    else:
        _emit("  No .git directory found — skipping pre-commit hook installation.")

    enable_live_drift = prompter.confirm(
        "Enable opt-in living-spec drift & scope-creep guard (verify.live_spec_drift)?",
        default=config.verify.live_spec_drift,
    )
    if enable_live_drift != config.verify.live_spec_drift:
        config.verify.live_spec_drift = enable_live_drift
        if not dry_run:
            config_path.write_text(
                render_project_config_yaml(config), encoding="utf-8", newline="\n"
            )
        actions.append(
            WizardAction(
                step=5,
                action="configure_live_spec_drift",
                detail=f"verify.live_spec_drift={str(enable_live_drift).lower()}",
                applied=not dry_run,
            )
        )

    current_coverage_enabled = config.verify.coverage != "off"
    enable_verify_coverage = prompter.confirm(
        "Enable opt-in orphan & unspecced code coverage guard (verify.coverage=warn)?",
        default=current_coverage_enabled,
    )
    if enable_verify_coverage != current_coverage_enabled:
        config.verify.coverage = "warn" if enable_verify_coverage else "off"
        if not dry_run:
            config_path.write_text(
                render_project_config_yaml(config), encoding="utf-8", newline="\n"
            )
        actions.append(
            WizardAction(
                step=5,
                action="configure_verify_coverage",
                detail=f"verify.coverage={config.verify.coverage}",
                applied=not dry_run,
            )
        )

    mcp_profile = prompter.select("MCP server tool profile:", _MCP_PROFILE_OPTIONS, default="full")
    mcp_snippet = render_mcp_snippet(profile=mcp_profile)
    _emit("\n  Copy-paste MCP server config for your AI IDE:")
    for snippet_line in mcp_snippet.splitlines():
        _emit(f"    {snippet_line}")
    _emit("  Tip: enable shell completion anytime with 'spechatch completion zsh --install'.")

    # ── Step 6: Optional Incubator Connection & Secrets ──────────────────────
    _emit("\n[6/7] Optional Incubator Connection & Secrets")
    configure_incubator = prompter.confirm(
        "Configure optional Incubator URL / database secrets now?",
        default=False,
    )
    if configure_incubator:
        inc_url = prompter.text("Incubator URL", default=_DEFAULT_LOCAL_INCUBATOR_URL).strip()
        db_url = prompter.secret(
            "Database URL (leave blank for default local SQLite; input hidden)"
        ).strip()
        api_key = prompter.secret(
            "Existing Incubator API key shk_* (leave blank if none yet; input hidden)"
        ).strip()
        auto_sync = prompter.confirm("Enable SPECHATCH_INCUBATOR_AUTO_SYNC?", default=False)

        secrets_target = local_secrets_path(resolved_cwd)
        secret_updates: list[tuple[str, str, bool]] = []
        if inc_url:
            secret_updates.append(("URL", inc_url, False))
        if db_url:
            secret_updates.append(("DATABASE_URL", db_url, True))
        if api_key:
            secret_updates.append(("API_KEY", api_key, True))
        secret_updates.append(("INCUBATOR_AUTO_SYNC", "true" if auto_sync else "false", False))

        for raw_key, val, is_sensitive in secret_updates:
            display_val = "(set, hidden)" if is_sensitive else val
            if not dry_run:
                put_secret(raw_key, val, path=secrets_target)
            actions.append(
                WizardAction(
                    step=6,
                    action="put_secret",
                    detail=f"SPECHATCH_{raw_key}={display_val} -> .spechatch/.env",
                    applied=not dry_run,
                )
            )

        # Optional Incubator superuser bootstrap when [incubator] extra is installed
        if not api_key and not yes and not dry_run:
            if _incubator_extra_installed():
                from spechatch.settings import load_settings

                eff_settings = load_settings(cwd=resolved_cwd, global_env=global_env)
                eff_url = inc_url or eff_settings.url
                eff_db = db_url or eff_settings.effective_database_url
                using_relative_sqlite = not db_url and eff_settings.database_url is None
                if _incubator_already_reachable(eff_url):
                    _emit(
                        f"  Warning: An Incubator server is already running at {eff_url}. "
                        "One Incubator serves all projects — reuse your existing API key "
                        "('spechatch secret put API_KEY <shk_...> --global --shared') "
                        "instead of initializing a second local SQLite database."
                    )
                elif using_relative_sqlite:
                    _emit(
                        "  Note: SPECHATCH_DATABASE_URL is unset — superuser bootstrap will "
                        "initialize './spechatch.db' in this directory. For multiple projects, "
                        "set SPECHATCH_DATABASE_URL globally to a single shared database."
                    )
                create_super = prompter.confirm(
                    "Initialize database & create Incubator superuser now?",
                    default=False,
                )
                if create_super:
                    admin_user = (
                        prompter.text("Superuser username", default="admin").strip() or "admin"
                    )
                    admin_pw = prompter.secret("Superuser password (min 8 chars)")
                    admin_pw_confirm = prompter.secret("Confirm superuser password")
                    if len(admin_pw) < 8 or admin_pw != admin_pw_confirm:
                        _emit(
                            "  Skipped superuser init: password must be >= 8 chars and match confirmation."
                        )
                    else:
                        super_status, generated_key = _bootstrap_incubator_superuser(
                            database_url=eff_db,
                            username=admin_user,
                            password=admin_pw,
                        )
                        if super_status == "exists":
                            _emit("  Superuser already exists in this database — skipped cleanly.")
                            actions.append(
                                WizardAction(
                                    step=6,
                                    action="admin_init",
                                    detail="Superuser already exists (skipped)",
                                    applied=False,
                                )
                            )
                        else:
                            if generated_key:
                                put_secret("API_KEY", generated_key, path=secrets_target)
                            _emit(
                                f"  Created Incubator superuser '{admin_user}' and saved API_KEY to .spechatch/.env."
                            )
                            actions.append(
                                WizardAction(
                                    step=6,
                                    action="admin_init",
                                    detail=f"Created superuser '{admin_user}' & saved API_KEY (hidden)",
                                    applied=True,
                                )
                            )
            else:
                _emit(
                    "  Tip: install 'spechatch[incubator]' and run 'spechatch admin init' "
                    "if you plan to host an Incubator server locally."
                )

    # ── Optional Brownfield Hatch Prompt (when 0 specs exist) ───────────────
    brownfield_candidates_found = 0
    hatched_specs_count = 0
    from spechatch.hatch import discover_brownfield_surfaces, hatch_candidates
    from spechatch.specs import discover_specs

    existing_specs, _ = discover_specs(config, resolved_cwd)
    if len(existing_specs) == 0:
        bf_report = discover_brownfield_surfaces(resolved_cwd, project_name=config.project)
        brownfield_candidates_found = len(bf_report.candidates)
        if brownfield_candidates_found > 0:
            batch_limit = min(brownfield_candidates_found, 5)
            hatch_now = prompter.confirm(
                f"Discovered {brownfield_candidates_found} brownfield source module(s). "
                f"Hatch starter draft specs for top {batch_limit} now?",
                default=False,
            )
            if hatch_now:
                hatch_report = hatch_candidates(
                    config,
                    resolved_cwd,
                    bf_report.candidates[:batch_limit],
                    dry_run=dry_run,
                )
                hatched_specs_count = hatch_report.created_count
                actions.append(
                    WizardAction(
                        step=6,
                        action="hatch_brownfield",
                        detail=(
                            f"Would hatch {len(hatch_report.results)} starter draft spec(s)"
                            if dry_run
                            else f"Hatched {hatched_specs_count} starter draft spec(s)"
                        ),
                        applied=not dry_run,
                    )
                )

    if not config.sandbox.enabled:
        configure_sandbox = prompter.confirm(
            "Configure zero-token IDE sandbox policies now?",
            default=False,
        )
        if configure_sandbox:
            selected_sb_targets = prompter.multi_select(
                "Select sandbox IDE targets:",
                _SANDBOX_TARGET_OPTIONS,
                defaults=["claude-code", "cursor", "jetbrains"],
            )
            if selected_sb_targets:
                config.sandbox.enabled = True
                config.sandbox.targets = [  # type: ignore[misc]
                    t for t in selected_sb_targets if t in SANDBOX_ADAPTERS
                ]
                if not dry_run:
                    config_path.write_text(render_project_config_yaml(config), encoding="utf-8")
                sb_report = compile_sandbox_policies(
                    config,
                    resolved_cwd,
                    dry_run=dry_run,
                )
                actions.append(
                    WizardAction(
                        step=6,
                        action="compile_sandbox",
                        detail=(
                            f"Would compile {len(sb_report.files)} sandbox file(s) "
                            f"for {', '.join(sb_report.targets)}"
                            if dry_run
                            else f"Compiled {len(sb_report.files)} sandbox file(s) "
                            f"for {', '.join(sb_report.targets)}"
                        ),
                        applied=not dry_run,
                    )
                )

    scaffold_shortcuts = prompter.confirm(
        "Generate or append managed sh-* Makefile / justfile shortcuts?",
        default=False,
    )
    if scaffold_shortcuts:
        shortcut_fmt = prompter.select(
            "Shortcut file format:",
            _SHORTCUT_FORMAT_OPTIONS,
            default="makefile",
        )
        shortcut_kinds = ["makefile", "justfile"] if shortcut_fmt == "both" else [shortcut_fmt]
        for shortcut_kind in shortcut_kinds:
            filename = "Makefile" if shortcut_kind == "makefile" else "justfile"
            target_path = resolved_cwd / filename
            mode = "create"
            if target_path.exists():
                _emit(f"  Found existing {filename}.")
                mode = prompter.select(
                    f"How would you like to handle existing {filename}?",
                    _EXISTING_SHORTCUT_ACTION_OPTIONS,
                    default="append",
                )
            if mode == "skip":
                actions.append(
                    WizardAction(
                        step=6,
                        action=f"skip_{shortcut_kind}",
                        detail=f"{filename} (skipped)",
                        applied=False,
                    )
                )
                continue

            if dry_run:
                verb = (
                    "Would append/update managed sh-* block in"
                    if mode == "append"
                    else ("Would overwrite" if mode == "overwrite" else "Would create")
                )
                actions.append(
                    WizardAction(
                        step=6,
                        action=f"create_{shortcut_kind}",
                        detail=f"{verb} {filename}",
                        applied=False,
                    )
                )
                continue

            try:
                if shortcut_kind == "makefile":
                    _, mk_action = create_makefile(
                        resolved_cwd,
                        append=(mode == "append"),
                        force=(mode == "overwrite"),
                    )
                    detail = f"{filename} ({mk_action})"
                else:
                    _, jf_action, _ = create_justfile(
                        resolved_cwd,
                        append=(mode == "append"),
                        force=(mode == "overwrite"),
                    )
                    detail = f"{filename} ({jf_action})"
                actions.append(
                    WizardAction(
                        step=6,
                        action=f"create_{shortcut_kind}",
                        detail=detail,
                        applied=True,
                    )
                )
            except (MakefileGenError, JustfileGenError) as exc:
                _emit(f"  Warning: could not update {filename}: {exc}")
                actions.append(
                    WizardAction(
                        step=6,
                        action=f"create_{shortcut_kind}_warning",
                        detail=str(exc),
                        applied=False,
                    )
                )

    scaffold_ci = prompter.confirm(
        f"Scaffold GitHub Actions verification workflow ({DEFAULT_WORKFLOW_REL_PATH.as_posix()})?",
        default=False,
    )
    if scaffold_ci:
        ci_target = resolved_cwd / DEFAULT_WORKFLOW_REL_PATH
        ci_overwrite = False
        ci_skip = False
        if ci_target.exists():
            _emit(f"  Found existing {DEFAULT_WORKFLOW_REL_PATH.as_posix()}.")
            ci_overwrite = prompter.confirm(
                f"Overwrite existing {DEFAULT_WORKFLOW_REL_PATH.as_posix()}?",
                default=False,
            )
            if not ci_overwrite:
                ci_skip = True
        if ci_skip:
            actions.append(
                WizardAction(
                    step=6,
                    action="skip_ci_workflow",
                    detail=f"{DEFAULT_WORKFLOW_REL_PATH.as_posix()} (skipped)",
                    applied=False,
                )
            )
        else:
            try:
                write_ci_workflow(
                    resolved_cwd,
                    config=config,
                    force=ci_overwrite,
                    dry_run=dry_run,
                )
                actions.append(
                    WizardAction(
                        step=6,
                        action="create_ci_workflow",
                        detail=(
                            f"Would write {DEFAULT_WORKFLOW_REL_PATH.as_posix()}"
                            if dry_run
                            else DEFAULT_WORKFLOW_REL_PATH.as_posix()
                        ),
                        applied=not dry_run,
                    )
                )
            except CIInitError as exc:
                _emit(f"  Warning: could not write CI workflow: {exc}")
                actions.append(
                    WizardAction(
                        step=6,
                        action="create_ci_workflow_warning",
                        detail=str(exc),
                        applied=False,
                    )
                )

    # ── Step 7: Summary & Local Health Check ─────────────────────────────────
    _emit("\n[7/7] Summary & Local Health Check")
    doctor_passed: bool | None = None
    doctor_errors = 0
    doctor_warnings = 0

    if not dry_run:
        report = run_doctor(resolved_cwd, global_env=global_env, skip_remote=True)
        doctor_passed = report.passed
        doctor_errors = report.error_count
        doctor_warnings = report.warn_count
        status_label = "PASSED" if report.passed else "FAILED"
        _emit(
            f"  Doctor (local): {status_label} "
            f"({len(report.checks)} check(s), {doctor_errors} error(s), {doctor_warnings} warning(s))"
        )
    else:
        _emit("  Dry run complete — no files were created or modified.")

    _emit("\nPlanned / Applied Actions:" if dry_run else "\nCompleted Actions:")
    for act in actions:
        prefix = "[dry-run]" if not act.applied else "[ok]     "
        _emit(f"  {prefix} Step {act.step}: {act.action} — {act.detail}")

    _emit("\nNext steps:")
    _emit("  1. /spechatch-checkpoint             # Start-of-session IDE readiness check")
    _emit("  2. spechatch status                  # Check repo health & active specs")
    _emit("  3. spechatch board --local           # Open the interactive Live Spec Board")
    _emit("  4. spechatch verify --staged         # Catch drift before committing")
    if brownfield_candidates_found > 0 and hatched_specs_count == 0:
        _emit(
            f"  5. spechatch hatch --dry-run         # Preview {brownfield_candidates_found} brownfield starter-spec candidate(s) (or -i to hatch)"
        )

    return WizardResult(
        project=config.project,
        dry_run=dry_run,
        config_path=str(config_path),
        actions=actions,
        mcp_snippet=mcp_snippet,
        doctor_passed=doctor_passed,
        doctor_errors=doctor_errors,
        doctor_warnings=doctor_warnings,
        brownfield_candidates_found=brownfield_candidates_found,
        hatched_specs_count=hatched_specs_count,
    )
