"""Verification, testing, security, CI, Git, doctor, and sandbox CLI handlers (000151)."""

from __future__ import annotations

import argparse
import getpass as getpass  # noqa: PLC0414
import glob
import json
import sys
from pathlib import Path

from spechatch.cli._common import (
    _cli_spinner,
    _resolve_active_locale,
    _resolve_cli_remote,
    _resolve_config_path,
)
from spechatch.client import IncubatorClient, IncubatorClientError
from spechatch.config import ConfigError, ProjectConfig, load_project_config
from spechatch.doctor import run_doctor
from spechatch.i18n import LocaleError
from spechatch.junit import (
    JUnitParseError,
    LessonMatch,
    attribute_cases_to_specs,
    detect_git_commit_and_branch,
    match_failed_cases_to_lessons,
    parse_junit_files,
    run_configured_runners,
)
from spechatch.lessons import collect_lessons
from spechatch.mcp_server import MCPServerError as MCPServerError  # noqa: PLC0414
from spechatch.mcp_server import run_mcp_server as run_mcp_server  # noqa: PLC0414
from spechatch.runner import validate_specs
from spechatch.sandbox import (
    SandboxError,
    compile_sandbox_policies,
    list_sandbox_targets,
)
from spechatch.settings import load_settings
from spechatch.specs import (
    SpecError,
    discover_specs,
)
from spechatch.verify import VerifyError, verify_repository


def _cmd_verify(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        with _cli_spinner(
            "Verifying repository and running linked tests...",
            cwd=cwd,
            global_env=global_env,
            enabled=bool(args.run_linked),
        ):
            report = verify_repository(
                config,
                cwd,
                staged=args.staged,
                diff_base=args.diff_base,
                spec_id=args.spec_id,
                strict_scope=args.strict_scope,
                lint_tests=True if args.lint_tests else None,
                run_linked=args.run_linked,
                check_roadmap=not args.no_roadmap,
                locale=active_locale,
                coverage=True if getattr(args, "coverage", False) else None,
                allow_orphan=bool(getattr(args, "allow_orphan", False)),
            )
    except (SpecError, VerifyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(report.model_dump_json(indent=2))
        return 0 if report.passed else 1

    for finding in report.findings:
        prefix = "WARN" if finding.severity == "warning" else "FAIL"
        loc = f" ({finding.spec_id})" if finding.spec_id else ""
        print(f"[{prefix}] [{finding.code}]{loc} {finding.message}")
        detail_parts: list[str] = []
        if finding.expected is not None:
            detail_parts.append(f"expected={finding.expected}")
        if finding.current is not None:
            detail_parts.append(f"current={finding.current}")
        if finding.commit is not None:
            detail_parts.append(f"commit={finding.commit}")
        if detail_parts:
            print(f"       {' | '.join(detail_parts)}")

    status_word = "PASSED" if report.passed else "FAILED"
    commit_suffix = f", commit={report.commit}" if report.commit else ""
    if report.coverage is not None:
        cov = report.coverage
        print(
            f"Coverage: {cov.covered_count}/{cov.total_source_files} modified source files "
            f"governed ({cov.coverage_pct:.1f}%), {cov.orphan_count} orphan file(s)."
        )
    print(
        f"Verify {status_word}: {report.specs_checked} spec(s) checked, "
        f"{len(report.findings)} finding(s) (mode={report.mode}{commit_suffix})."
    )
    return 0 if report.passed else 1


def _cmd_test_ingest(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    raw_patterns: list[str] = list(args.junit or [])
    if not raw_patterns:
        print("Error: specify at least one --junit <path_or_glob> file to ingest.", file=sys.stderr)
        return 1

    xml_paths: list[Path] = []
    for pattern in raw_patterns:
        p = Path(pattern)
        if p.is_absolute():
            matched = [Path(m) for m in sorted(glob.glob(pattern, recursive=True))]
        else:
            matched = [Path(m) for m in sorted(glob.glob(str(cwd / pattern), recursive=True))]
        xml_paths.extend(m for m in matched if m.is_file())

    if not xml_paths:
        print(f"Error: no JUnit XML files matched: {', '.join(raw_patterns)}", file=sys.stderr)
        return 1

    try:
        cases = parse_junit_files(xml_paths)
    except JUnitParseError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    specs, _ = discover_specs(config, cwd)
    attributions = attribute_cases_to_specs(cases, specs)
    active_lessons, _ = collect_lessons(config, cwd, status="active")
    lesson_matches = match_failed_cases_to_lessons(cases, active_lessons)
    lessons_by_test: dict[str, list[LessonMatch]] = {}
    for lm in lesson_matches:
        for tid in lm.matched_tests:
            lessons_by_test.setdefault(tid, []).append(lm)

    regressed = [a for a in attributions if a.failed_count > 0]
    printed_tests: set[str] = set()
    for item in attributions:
        label = "REGRESSED" if item.failed_count > 0 else "HEALTHY"
        print(
            f"[{label}] {item.spec_id}: {item.executed_count} executed, {item.failed_count} failed"
        )
        for test_id in item.failed_tests:
            printed_tests.add(test_id)
            print(f"  - {test_id}")
            for lm in lessons_by_test.get(test_id, []):
                print(
                    f"    -> Matched Lesson {lm.lesson_id} [{lm.severity}]: {lm.title} "
                    f"— see {lm.file_path}"
                )

    unattributed_matches = [
        lm for lm in lesson_matches if any(tid not in printed_tests for tid in lm.matched_tests)
    ]
    if unattributed_matches:
        print("Matched Lessons (failed tests):")
        for lm in unattributed_matches:
            tests_str = ", ".join(lm.matched_tests)
            print(
                f"  -> {lm.lesson_id} [{lm.severity}]: {lm.title} "
                f"(tests: {tests_str}) — see {lm.file_path}"
            )

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    if use_remote:
        client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        try:
            res = client.ingest_tests(
                config.project,
                commit_sha=args.commit,
                branch=args.branch,
                results=[a.model_dump() for a in attributions],
            )
            print(
                f"Ingested {res['specs_updated']} spec(s) to incubator "
                f"({len(res['regressed_spec_ids'])} regressed, {len(res['healthy_spec_ids'])} healthy)."
            )
        except IncubatorClientError as exc:
            if is_auto:
                print(f"Warning: auto-sync skipped test ingest ({exc}).", file=sys.stderr)
            else:
                print(f"Error: {exc}", file=sys.stderr)
                return 1

    print(
        f"Attributed {len(cases)} test case(s) across {len(attributions)} spec(s): "
        f"{len(regressed)} regressed."
    )
    return 1 if regressed else 0


def _cmd_test_run(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    auto_commit, auto_branch = detect_git_commit_and_branch(cwd)
    commit_sha = args.commit or auto_commit
    branch = args.branch or auto_branch
    runner_filter = getattr(args, "runner", None)

    active_run_id: str | None = None
    remote_client: IncubatorClient | None = None
    if use_remote:
        remote_client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        try:
            started = remote_client.start_test_run(
                config.project,
                runner=runner_filter or (", ".join(sorted(config.tests.runners)) or "tests"),
                branch=branch,
                commit_sha=commit_sha,
            )
            rid = started.get("run_id")
            if isinstance(rid, str) and rid:
                active_run_id = rid
        except IncubatorClientError:
            active_run_id = None

    ingested_ok = False
    try:
        try:
            with _cli_spinner("Running configured test runners...", cwd=cwd, global_env=global_env):
                cases, runner_errors, any_failed = run_configured_runners(
                    config, cwd, runner_filter=runner_filter
                )
        except JUnitParseError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        for err in runner_errors:
            print(f"Error: {err}", file=sys.stderr)

        specs, _ = discover_specs(config, cwd)
        attributions = attribute_cases_to_specs(cases, specs)
        active_lessons, _ = collect_lessons(config, cwd, status="active")
        lesson_matches = match_failed_cases_to_lessons(cases, active_lessons)
        lessons_by_test: dict[str, list[LessonMatch]] = {}
        for lm in lesson_matches:
            for tid in lm.matched_tests:
                lessons_by_test.setdefault(tid, []).append(lm)

        regressed = [a for a in attributions if a.failed_count > 0]
        printed_tests: set[str] = set()

        for item in attributions:
            label = "REGRESSED" if item.failed_count > 0 else "HEALTHY"
            print(
                f"[{label}] {item.spec_id}: {item.executed_count} executed, {item.failed_count} failed"
            )
            for test_id in item.failed_tests:
                printed_tests.add(test_id)
                print(f"  - {test_id}")
                for lm in lessons_by_test.get(test_id, []):
                    print(
                        f"    -> Matched Lesson {lm.lesson_id} [{lm.severity}]: {lm.title} "
                        f"— see {lm.file_path}"
                    )

        unattributed_matches = [
            lm for lm in lesson_matches if any(tid not in printed_tests for tid in lm.matched_tests)
        ]
        if unattributed_matches:
            print("Matched Lessons (failed tests):")
            for lm in unattributed_matches:
                tests_str = ", ".join(lm.matched_tests)
                print(
                    f"  -> {lm.lesson_id} [{lm.severity}]: {lm.title} "
                    f"(tests: {tests_str}) — see {lm.file_path}"
                )

        if use_remote and attributions and remote_client is not None:
            try:
                res = remote_client.ingest_tests(
                    config.project,
                    commit_sha=commit_sha,
                    branch=branch,
                    run_id=active_run_id,
                    results=[a.model_dump() for a in attributions],
                )
                ingested_ok = True
                print(
                    f"Ingested {res['specs_updated']} spec(s) to incubator "
                    f"({len(res['regressed_spec_ids'])} regressed, {len(res['healthy_spec_ids'])} healthy)."
                )
            except IncubatorClientError as exc:
                if is_auto:
                    print(f"Warning: auto-sync skipped test ingest ({exc}).", file=sys.stderr)
                else:
                    print(f"Error: {exc}", file=sys.stderr)
                    return 1
    finally:
        if active_run_id and not ingested_ok and remote_client is not None:
            try:
                remote_client.finish_test_run(config.project, run_id=active_run_id)
            except IncubatorClientError:
                pass

    print(
        f"Ran tests: {len(cases)} case(s) across {len(attributions)} spec(s): "
        f"{len(regressed)} regressed."
    )
    return 1 if (any_failed or runner_errors or regressed) else 0


def _cmd_test(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    if args.spec_id == "run":
        return _cmd_test_run(args, cwd, global_env=global_env)
    if args.spec_id == "ingest" or args.junit:
        return _cmd_test_ingest(args, cwd, global_env=global_env)

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        with _cli_spinner(
            "Running linked spec tests...",
            cwd=cwd,
            global_env=global_env,
            enabled=bool(args.run_linked),
        ):
            results = validate_specs(
                config,
                cwd,
                spec_id=args.spec_id,
                run_linked=args.run_linked,
            )
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not results:
        print(f"No specs found under '{config.paths.specs_dir}'.")
        return 0

    failed_count = 0
    for res in results:
        label = "PASS" if res.passed else "FAIL"
        print(f"[{label}] {res.spec_id} ({res.kind}, status={res.status})")
        for issue in res.issues:
            print(f"  - [{issue.code}] {issue.message}")
        if not res.passed:
            failed_count += 1

    print(
        f"Checked {len(results)} spec(s): {len(results) - failed_count} passed, {failed_count} failed (mode={config.mode})."
    )
    return 1 if failed_count > 0 else 0


def _emit_security_output(
    serialized: str,
    output_path: str | None,
    cwd: Path,
    *,
    label: str,
) -> None:
    if output_path:
        dest = Path(output_path)
        if not dest.is_absolute():
            dest = cwd / dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(serialized + "\n", encoding="utf-8", newline="\n")
        print(f"Wrote {label} to {output_path}.")
    else:
        print(serialized)


def _cmd_security(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.security_audit import (
        ALL_CATEGORIES,
        Category,
        Severity,
        run_security_audit,
    )
    from spechatch.security_scan import SecurityScanError, render_sarif, run_security_scan

    sub = getattr(args, "security_command", None)
    if sub not in ("audit", "scan"):
        print(
            "Usage: spechatch security {audit|scan} [options]",
            file=sys.stderr,
        )
        return 1

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    output_path: str | None = getattr(args, "output", None)
    as_sarif = bool(getattr(args, "as_sarif", False))
    as_json = bool(getattr(args, "as_json", False))

    if sub == "audit":
        raw_cat = str(getattr(args, "category", "all"))
        categories: list[Category] = (
            list(ALL_CATEGORIES) if raw_cat == "all" else [raw_cat]  # type: ignore[list-item]
        )
        fail_on: Severity = getattr(args, "fail_on", "high")

        report = run_security_audit(
            config,
            cwd,
            categories=categories,
            fail_on=fail_on,
            global_env=global_env,
        )

        if as_sarif:
            _emit_security_output(
                json.dumps(render_sarif(report), indent=2),
                output_path,
                cwd,
                label="SARIF report",
            )
            return 0 if report.passed else 1

        if as_json:
            _emit_security_output(
                json.dumps(report.model_dump(mode="json"), indent=2),
                output_path,
                cwd,
                label="JSON audit report",
            )
            return 0 if report.passed else 1

        badge = "PASS" if report.passed else "FAIL"
        print(
            f"[{badge}] Security audit for {report.project} "
            f"(scanned {report.scanned_files} file(s), fail-on: {report.fail_on})"
        )
        counts = report.summary_by_severity
        print(
            f"Summary: critical={counts.get('critical', 0)} high={counts.get('high', 0)} "
            f"medium={counts.get('medium', 0)} low={counts.get('low', 0)}"
        )
        if report.findings:
            print("\nFindings:")
            for f in report.findings:
                loc = f"{f.file}:{f.line}" if f.line is not None else f.file
                print(f"  [{f.severity.upper()}] ({f.category}) {f.code} at {loc}")
                print(f"    {f.message}")
                if f.redacted_preview:
                    print(f"    Preview: {f.redacted_preview}")
                print(f"    Remediation: {f.remediation}")
        else:
            print("No security findings detected.")
        return 0 if report.passed else 1

    # sub == "scan"
    scanner_names: list[str] | None = getattr(args, "scanners", None) or None
    include_audit = bool(getattr(args, "include_audit", False))
    scan_fail_on: Severity | None = getattr(args, "fail_on", None)
    allow_missing = bool(getattr(args, "allow_missing", False))

    try:
        with _cli_spinner("Running security scanners...", cwd=cwd, global_env=global_env):
            scan_report = run_security_scan(
                config,
                cwd,
                scanner_names=scanner_names,
                include_audit=include_audit,
                fail_on=scan_fail_on,
                allow_missing=allow_missing,
                global_env=global_env,
            )
    except SecurityScanError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if as_sarif:
        _emit_security_output(
            json.dumps(render_sarif(scan_report), indent=2),
            output_path,
            cwd,
            label="SARIF report",
        )
        return 0 if scan_report.passed else 1

    if as_json:
        _emit_security_output(
            json.dumps(scan_report.model_dump(mode="json"), indent=2),
            output_path,
            cwd,
            label="JSON scan report",
        )
        return 0 if scan_report.passed else 1

    badge = "PASS" if scan_report.passed else "FAIL"
    print(
        f"[{badge}] Security scan for {scan_report.project} "
        f"(scanners: {len(scan_report.scanners_run)}, fail-on: {scan_report.fail_on})"
    )
    if scan_report.scanners_run:
        for sr in scan_report.scanners_run:
            extra = f" — {sr.error}" if sr.error else f" ({sr.findings_count} finding(s))"
            print(f"  [{sr.status.upper()}] {sr.name} ({sr.format}){extra}")
    elif not scan_report.include_audit:
        print("No scanners configured under `security.scanners` in spechatch.project.yml.")
    counts = scan_report.summary_by_severity
    print(
        f"Summary: critical={counts.get('critical', 0)} high={counts.get('high', 0)} "
        f"medium={counts.get('medium', 0)} low={counts.get('low', 0)}"
    )
    if scan_report.findings:
        print("\nFindings:")
        for f in scan_report.findings:
            loc = f"{f.file}:{f.line}" if f.line is not None else f.file
            print(f"  [{f.severity.upper()}] ({f.category}) {f.code} at {loc}")
            print(f"    {f.message}")
            if f.redacted_preview:
                print(f"    Preview: {f.redacted_preview}")
            print(f"    Remediation: {f.remediation}")
    else:
        print("No security findings detected.")
    return 0 if scan_report.passed else 1


def _cmd_ci(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.ci_init import (
        CIInitError,
        build_ci_summary,
        render_ci_summary_markdown,
        write_ci_workflow,
    )

    action = getattr(args, "ci_action", None)
    if action == "init":
        config_path = _resolve_config_path(args.config, cwd)
        config = None
        if config_path.is_file():
            try:
                config = load_project_config(config_path)
            except ConfigError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1

        branches = tuple(b.strip() for b in (args.branches or "").split(",") if b.strip()) or (
            "main",
            "develop",
        )
        out_path = Path(args.path) if args.path else None
        try:
            written, content = write_ci_workflow(
                cwd,
                config,
                provider=args.provider,
                path=out_path,
                branches=branches,
                python_version=args.python_version,
                with_remote=not bool(args.no_remote),
                with_pr_comment=not bool(args.no_pr_comment),
                force=bool(args.force),
                dry_run=bool(args.dry_run),
            )
        except CIInitError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if args.dry_run:
            print(content, end="")
            return 0

        try:
            rel = written.resolve().relative_to(cwd.resolve()).as_posix()
        except ValueError:
            rel = written.as_posix()
        print(f"Wrote GitHub Actions workflow to {rel}.")
        return 0

    if action == "summary":
        config_path = _resolve_config_path(args.config, cwd)
        try:
            config = load_project_config(config_path)
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        effective_locale = _resolve_active_locale(
            args,
            cwd,
            project_locale=config.locale,
            global_env=global_env,
        )
        summary = build_ci_summary(
            config,
            cwd,
            base_ref=args.base_ref,
            check_roadmap=not bool(args.no_roadmap),
            locale=effective_locale,
        )
        if args.as_json:
            output_text = json.dumps(summary.model_dump(mode="json"), indent=2) + "\n"
        else:
            output_text = render_ci_summary_markdown(summary)

        if args.output:
            raw_out = Path(args.output)
            target = raw_out if raw_out.is_absolute() else (cwd / raw_out)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(output_text, encoding="utf-8", newline="\n")
        else:
            print(output_text, end="")

        return 0 if summary.passed else 1

    if action == "pr-comment":
        from spechatch.ci_pr_comment import (
            build_pr_comment_report,
            render_pr_comment_markdown,
        )

        config_path = _resolve_config_path(args.config, cwd)
        try:
            config = load_project_config(config_path)
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        try:
            effective_locale = _resolve_active_locale(
                args,
                cwd,
                project_locale=config.locale,
                global_env=global_env,
            )
        except LocaleError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        try:
            report = build_pr_comment_report(
                config,
                cwd,
                diff_base=args.diff_base,
                check_roadmap=not bool(args.no_roadmap),
                lint_tests=True if args.lint_tests else None,
                include_security=bool(args.include_security),
                locale=effective_locale,
                global_env=global_env,
                coverage=True if getattr(args, "coverage", False) else None,
                allow_orphan=bool(getattr(args, "allow_orphan", False)),
            )
        except (SpecError, VerifyError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if args.as_json:
            output_text = json.dumps(report.model_dump(mode="json"), indent=2) + "\n"
        else:
            output_text = render_pr_comment_markdown(
                report,
                include_footer=not bool(args.no_footer),
            )

        if args.output:
            raw_out = Path(args.output)
            target = raw_out if raw_out.is_absolute() else (cwd / raw_out)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(output_text, encoding="utf-8", newline="\n")
        else:
            print(output_text, end="")

        return 0 if report.passed else 1

    print(
        "Error: specify 'init', 'summary', or 'pr-comment' after 'spechatch ci'.", file=sys.stderr
    )
    return 1


def _cmd_git(args: argparse.Namespace, cwd: Path) -> int:
    from spechatch.git_pr import GitPrError, generate_pr_content

    if args.git_action != "pr":
        print("Error: specify a git subcommand (e.g. 'spechatch git pr').", file=sys.stderr)
        return 1

    config_path = _resolve_config_path(args.config, cwd)
    config: ProjectConfig | None = None
    if args.config is not None or config_path.is_file():
        try:
            config = load_project_config(config_path)
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    auto_check_override: bool | None = False if args.no_auto_check else None
    try:
        result = generate_pr_content(
            cwd,
            config=config,
            from_branch=args.from_branch,
            to_branch=args.to_branch,
            template_path=args.template,
            auto_check_override=auto_check_override,
            locale=getattr(args, "lang", None),
        )
    except (GitPrError, LocaleError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        rendered = result.model_dump_json(indent=2) + "\n"
    else:
        show_title = bool(args.title) or (not args.title and not args.description)
        show_description = bool(args.description) or (not args.title and not args.description)
        if show_title and show_description:
            rendered = f"# {result.title}\n\n{result.description}"
        elif show_title:
            rendered = f"{result.title}\n"
        else:
            rendered = result.description

    if args.output:
        out_path = Path(args.output)
        if not out_path.is_absolute():
            out_path = cwd / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8", newline="\n")
        return 0

    sys.stdout.write(rendered)
    return 0


def _cmd_doctor(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    from spechatch.doctor import DEFAULT_TOKEN_BUDGET, render_token_budget_table

    raw_budget = getattr(args, "token_budget", None)
    include_tokens = bool(getattr(args, "tokens", False)) or raw_budget is not None
    token_budget = DEFAULT_TOKEN_BUDGET if raw_budget is None else int(raw_budget)
    if token_budget < 1:
        print("Error: --token-budget must be a positive integer (>= 1).", file=sys.stderr)
        return 1

    import spechatch.cli as _cli_facade

    cfg_path = _resolve_config_path(args.config, cwd) if args.config else None
    with _cli_spinner(
        "Running workspace & Incubator diagnostics...",
        cwd=cwd,
        global_env=global_env,
        enabled=not bool(args.skip_remote),
    ):
        report = run_doctor(
            cwd,
            config_path=cfg_path,
            global_env=global_env,
            skip_remote=bool(args.skip_remote),
            timeout=float(args.timeout),
            strict=bool(args.strict),
            include_tokens=include_tokens,
            token_budget=token_budget,
            stdout_encoding=_cli_facade._ORIGINAL_STDOUT_ENCODING,
        )
    if args.as_json:
        print(json.dumps(report.model_dump(), indent=2))
        return 0 if report.passed else 1

    for check in report.checks:
        tag = {"ok": "OK  ", "warn": "WARN", "error": "FAIL"}[check.status]
        print(f"[{tag}] {check.name:13s} {check.summary}")
        if check.hint:
            print(f"       -> {check.hint}")

    if report.token_budget is not None:
        print(render_token_budget_table(report.token_budget))

    verdict = "PASSED" if report.passed else "FAILED"
    print(
        f"Doctor {verdict}: {len(report.checks)} check(s), "
        f"{report.error_count} error(s), {report.warn_count} warning(s)."
    )
    return 0 if report.passed else 1


def _cmd_sandbox(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    del global_env
    sub = getattr(args, "sandbox_subcommand", None)
    if sub == "targets":
        targets_info = list_sandbox_targets()
        if getattr(args, "as_json", False):
            print(
                json.dumps(
                    {"targets": [t.model_dump(mode="json") for t in targets_info]},
                    indent=2,
                )
            )
            return 0
        for item in targets_info:
            caps = [
                f"fs={'yes' if item.supports_filesystem else 'no'}",
                f"net-domains={'yes' if item.supports_network_domains else 'no'}",
                f"env-deny={'yes' if item.supports_env_deny else 'no'}",
            ]
            paths = ", ".join(item.output_paths)
            print(f"  {item.target:12s}  {paths}  ({', '.join(caps)})")
            print(f"                {item.notes}")
        return 0

    if sub not in ("compile", "sync"):
        print(
            "Error: specify 'compile', 'sync', or 'targets' after 'spechatch sandbox'.",
            file=sys.stderr,
        )
        return 1

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    check_only = bool(getattr(args, "check", False))
    dry_run = bool(getattr(args, "dry_run", False))
    include_global = bool(getattr(args, "include_global", False))
    cli_targets = list(getattr(args, "target", None) or [])

    try:
        report = compile_sandbox_policies(
            config,
            cwd,
            targets=cli_targets or None,
            dry_run=dry_run,
            check_only=check_only,
            include_global=include_global,
        )
    except SandboxError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if getattr(args, "as_json", False):
        payload = {
            "enabled": report.enabled,
            "targets": list(report.targets),
            "dry_run": report.dry_run,
            "drift_count": report.drift_count,
            "warnings": list(report.warnings),
            "files": [
                {
                    "target": f.target,
                    "path": f.display_path,
                    "action": f.action,
                    "global_scope": f.global_scope,
                    "warnings": list(f.warnings),
                    "diff": f.diff,
                }
                for f in report.files
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        prefix = "[dry-run] " if (dry_run and not check_only) else ""
        if not report.files:
            for warn in report.warnings:
                print(warn)
        else:
            for compiled in report.files:
                print(f"{prefix}{compiled.action:14s} {compiled.display_path} ({compiled.target})")
                if dry_run and compiled.diff:
                    print(
                        compiled.diff,
                        end="" if compiled.diff.endswith("\n") else "\n",
                    )
            for warn in report.warnings:
                print(f"Warning: {warn}", file=sys.stderr)

    if check_only and report.drift_count > 0:
        if not getattr(args, "as_json", False):
            print(
                f"Sandbox drift detected in {report.drift_count} file(s). "
                "Run 'spechatch sandbox compile' to update.",
                file=sys.stderr,
            )
        return 1
    return 0
