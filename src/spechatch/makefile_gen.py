"""Automatic Makefile generator with collision-free `sh-*` spechatch shortcuts."""

from __future__ import annotations

from pathlib import Path

MANAGED_BEGIN = "# --- spechatch:begin ---"
MANAGED_END = "# --- spechatch:end ---"


class MakefileGenError(Exception):
    """Raised on Makefile generation conflicts, invalid paths, or malformed markers."""


def detect_spechatch_runner(cwd: Path) -> str:
    """Detect the preferred spechatch CLI invocation prefix for `cwd`."""
    if (cwd / "pyproject.toml").is_file() and (cwd / "uv.lock").is_file():
        return "uv run spechatch"
    return "spechatch"


def render_makefile_block(*, runner: str, include_incubator: bool = True) -> str:
    """Render a deterministic, TAB-indented managed Makefile block of `sh-*` shortcuts."""
    local_targets = [
        "sh-help",
        "sh-init",
        "sh-constitute",
        "sh-new",
        "sh-test",
        "sh-test-run",
        "sh-verify",
        "sh-doctor",
        "sh-roadmap",
        "sh-roadmap-diff",
        "sh-step",
        "sh-agents",
        "sh-hooks",
        "sh-secret-list",
        "sh-blueprint",
        "sh-man",
        "sh-mcp",
    ]
    incubator_targets = [
        "sh-serve",
        "sh-ping",
        "sh-bootstrap",
        "sh-sync",
        "sh-context",
        "sh-claim",
        "sh-approve",
        "sh-revise",
        "sh-epic",
    ]
    all_targets = local_targets + (incubator_targets if include_incubator else [])
    phony_line = ".PHONY: " + " ".join(all_targets)

    lines: list[str] = [
        MANAGED_BEGIN,
        "# Managed by `spechatch create makefile` — edit outside these markers freely.",
        f"SPECHATCH ?= {runner}",
        "",
        phony_line,
        "",
        "sh-help:",
        '\t@printf "spechatch Makefile shortcuts (SPECHATCH=$(SPECHATCH)):\\n\\n"',
        '\t@printf "  Local SDD Shortcuts:\\n"',
        '\t@printf "    %-22s %s\\n" "make sh-init" "Generate spechatch.project.yml (ARGS=--scan)"',
        '\t@printf "    %-22s %s\\n" "make sh-constitute" "Generate specs/constitution.md (ARGS=--scan)"',
        '\t@printf "    %-22s %s\\n" "make sh-new" "Create spec (KIND=spec TITLE=\\"...\\" [REMOTE=1])"',
        '\t@printf "    %-22s %s\\n" "make sh-test" "Validate spec frontmatter, links & clarify markers"',
        '\t@printf "    %-22s %s\\n" "make sh-test-run" "Run configured test runners ([REMOTE=1] [RUNNER=...])"',
        '\t@printf "    %-22s %s\\n" "make sh-verify" "Verify specs, roadmap & drift ([STAGED=1])"',
        '\t@printf "    %-22s %s\\n" "make sh-doctor" "Audit config, specs, hooks, agents, secrets & DB"',
        '\t@printf "    %-22s %s\\n" "make sh-roadmap" "Sync specs/ROADMAP.md ([REMOTE=1])"',
        '\t@printf "    %-22s %s\\n" "make sh-roadmap-diff" "Check specs/ROADMAP.md for drift"',
        '\t@printf "    %-22s %s\\n" "make sh-step" "Report tasks.md progress (ID=000001 [REMOTE=1])"',
        '\t@printf "    %-22s %s\\n" "make sh-agents" "Sync bundled AI agent skills & rules"',
        '\t@printf "    %-22s %s\\n" "make sh-hooks" "Install .git/hooks/pre-commit verification shim"',
        '\t@printf "    %-22s %s\\n" "make sh-secret-list" "List stored spechatch secrets (masked)"',
        '\t@printf "    %-22s %s\\n" "make sh-blueprint" "Scaffold blueprint (NAME=\\"...\\")"',
        '\t@printf "    %-22s %s\\n" "make sh-man" "Open Unix man page ([CMD=new])"',
        '\t@printf "    %-22s %s\\n" "make sh-mcp" "Start native MCP server (stdio)"',
    ]

    if include_incubator:
        lines.extend(
            [
                '\t@printf "\\n  Incubator & Team Shortcuts:\\n"',
                '\t@printf "    %-22s %s\\n" "make sh-serve" "Start FastAPI Incubator server"',
                '\t@printf "    %-22s %s\\n" "make sh-ping" "Healthcheck server & DB ([DB=1] [JSON=1])"',
                '\t@printf "    %-22s %s\\n" "make sh-bootstrap" "Seed Incubator counters & ledger from specs/"',
                '\t@printf "    %-22s %s\\n" "make sh-sync" "Reconcile offline DRAFT-* specs with Incubator"',
                '\t@printf "    %-22s %s\\n" "make sh-context" "Fetch project orientation context ([ID=000001])"',
                '\t@printf "    %-22s %s\\n" "make sh-claim" "Claim or release TTL lease (ID=000001 [RELEASE=1])"',
                '\t@printf "    %-22s %s\\n" "make sh-approve" "Record human approval (ID=000001 PHASE=plan)"',
                '\t@printf "    %-22s %s\\n" "make sh-revise" "Open living revision (ID=000001 SUMMARY=\\"...\\")"',
                '\t@printf "    %-22s %s\\n" "make sh-epic" "Show epic roll-up status (ID=E-0001)"',
            ]
        )

    lines.extend(
        [
            "",
            "sh-init:",
            "\t$(SPECHATCH) init $(ARGS)",
            "",
            "sh-constitute:",
            "\t$(SPECHATCH) constitute $(ARGS)",
            "",
            "sh-new:",
            '\t$(SPECHATCH) new $(or $(KIND),spec) "$(TITLE)" $(if $(REMOTE),--remote,) $(ARGS)',
            "",
            "sh-test:",
            "\t$(SPECHATCH) test $(ARGS)",
            "",
            "sh-test-run:",
            "\t$(SPECHATCH) test run $(if $(RUNNER),--runner $(RUNNER),) $(if $(REMOTE),--remote,) $(ARGS)",
            "",
            "sh-verify:",
            "\t$(SPECHATCH) verify $(if $(STAGED),--staged,) $(ARGS)",
            "",
            "sh-doctor:",
            "\t$(SPECHATCH) doctor $(if $(SKIP_REMOTE),--skip-remote,) $(if $(STRICT),--strict,) $(if $(JSON),--json,) $(ARGS)",
            "",
            "sh-roadmap:",
            "\t$(SPECHATCH) roadmap sync $(if $(REMOTE),--remote,) $(ARGS)",
            "",
            "sh-roadmap-diff:",
            "\t$(SPECHATCH) roadmap diff $(ARGS)",
            "",
            "sh-step:",
            "\t$(SPECHATCH) step $(ID) $(if $(REMOTE),--remote,) $(ARGS)",
            "",
            "sh-agents:",
            "\t$(SPECHATCH) agents sync $(ARGS)",
            "",
            "sh-hooks:",
            "\t$(SPECHATCH) install-hooks $(ARGS)",
            "",
            "sh-secret-list:",
            "\t$(SPECHATCH) secret list $(ARGS)",
            "",
            "sh-blueprint:",
            '\t$(SPECHATCH) create blueprint --name "$(NAME)" $(ARGS)',
            "",
            "sh-man:",
            "\t$(SPECHATCH) man $(CMD) $(ARGS)",
            "",
            "sh-mcp:",
            "\t$(SPECHATCH) mcp $(ARGS)",
        ]
    )

    if include_incubator:
        lines.extend(
            [
                "",
                "sh-serve:",
                "\t$(SPECHATCH) serve $(ARGS)",
                "",
                "sh-ping:",
                "\t$(SPECHATCH) ping $(if $(DB),--db,) $(if $(JSON),--json,) $(ARGS)",
                "",
                "sh-bootstrap:",
                "\t$(SPECHATCH) bootstrap $(ARGS)",
                "",
                "sh-sync:",
                "\t$(SPECHATCH) sync $(ARGS)",
                "",
                "sh-context:",
                "\t$(SPECHATCH) context $(if $(ID),--spec $(ID),) $(ARGS)",
                "",
                "sh-claim:",
                "\t$(SPECHATCH) claim $(ID) $(if $(RELEASE),--release,) $(ARGS)",
                "",
                "sh-approve:",
                "\t$(SPECHATCH) approve $(ID) --phase $(or $(PHASE),plan) $(ARGS)",
                "",
                "sh-revise:",
                '\t$(SPECHATCH) revise $(ID) --summary "$(SUMMARY)" $(ARGS)',
                "",
                "sh-epic:",
                "\t$(SPECHATCH) epic status $(ID) $(ARGS)",
            ]
        )

    lines.extend(["", MANAGED_END, ""])
    return "\n".join(lines)


def create_makefile(
    cwd: Path,
    *,
    directory: str | None = None,
    output_path: str | None = None,
    runner: str | None = None,
    include_incubator: bool = True,
    append: bool = False,
    force: bool = False,
) -> tuple[Path, str]:
    """Create or update a Makefile with managed `sh-*` spechatch shortcuts.

    Returns `(target_path, action)` where `action` is `'created'`, `'overwritten'`,
    `'appended'`, or `'updated'`.
    """
    base_dir = cwd.resolve()
    if directory is not None:
        dir_path = Path(directory)
        base_dir = dir_path.resolve() if dir_path.is_absolute() else (base_dir / dir_path).resolve()

    if output_path is not None:
        out = Path(output_path)
        target = out.resolve() if out.is_absolute() else (base_dir / out).resolve()
    else:
        target = base_dir / "Makefile"

    effective_runner = (
        runner.strip() if runner and runner.strip() else detect_spechatch_runner(cwd.resolve())
    )
    block = render_makefile_block(runner=effective_runner, include_incubator=include_incubator)

    if target.exists():
        if append:
            existing = target.read_text(encoding="utf-8")
            has_begin = MANAGED_BEGIN in existing
            has_end = MANAGED_END in existing
            if has_begin != has_end:
                raise MakefileGenError(
                    f"Malformed spechatch managed markers in {target}: "
                    f"expected both '{MANAGED_BEGIN}' and '{MANAGED_END}'."
                )
            if has_begin and has_end:
                begin_idx = existing.index(MANAGED_BEGIN)
                end_idx = existing.index(MANAGED_END)
                if end_idx < begin_idx:
                    raise MakefileGenError(
                        f"Malformed spechatch managed markers in {target}: end marker precedes begin marker."
                    )
                end_after = end_idx + len(MANAGED_END)
                if end_after < len(existing) and existing[end_after] == "\n":
                    end_after += 1
                updated = existing[:begin_idx] + block + existing[end_after:]
                target.write_text(updated, encoding="utf-8", newline="\n")
                return target, "updated"

            separator = "" if not existing else ("\n" if existing.endswith("\n") else "\n\n")
            target.write_text(existing + separator + block, encoding="utf-8", newline="\n")
            return target, "appended"

        if not force:
            raise MakefileGenError(
                f"Makefile already exists at {target}. Pass --append to add/update the managed "
                "spechatch block, or --force to overwrite."
            )

        target.write_text(block, encoding="utf-8", newline="\n")
        return target, "overwritten"

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(block, encoding="utf-8", newline="\n")
    return target, "created"
