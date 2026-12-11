"""Zero-dependency interactive wizard and `?keyword` file/glob picker for `spechatch decisions add`."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from spechatch.decisions import _SKIP_DIRS, find_matching_repo_files
from spechatch.specs import SpecRecord

InputFn = Callable[[str], str]
OutputFn = Callable[[str], None]


@dataclass(frozen=True)
class WizardDecisionInput:
    """Collected fields returned by the interactive decision wizard."""

    choice: str
    reason: str
    rejected: list[str] = field(default_factory=list)
    specs: list[str] = field(default_factory=list)
    scope: list[str] = field(default_factory=list)
    confirmed: bool = True


def search_repo_paths(cwd: Path, keyword: str, *, limit: int = 20) -> list[str]:
    """Return up to `limit` repo-relative POSIX directories (`dir/**`) and files matching `keyword`."""
    if not cwd.is_dir():
        return []
    needle = keyword.strip().lower()
    dirs_found: list[str] = []
    files_found: list[str] = []

    for root, dirs, files in os.walk(cwd):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
        rel_root = Path(root).relative_to(cwd)
        for dname in dirs:
            rel_dir = (rel_root / dname).as_posix()
            if not needle or needle in rel_dir.lower():
                dirs_found.append(f"{rel_dir}/**")
        for fname in sorted(files):
            rel_file = (rel_root / fname).as_posix()
            if not needle or needle in rel_file.lower():
                files_found.append(rel_file)

    combined = [*dirs_found, *files_found]
    return combined[:limit]


@contextmanager
def _posix_path_readline_completer(cwd: Path, *, enabled: bool) -> Iterator[None]:
    """Enable POSIX readline path Tab-completion while prompting for scope globs."""
    if not enabled or sys.platform == "win32":
        yield
        return
    try:
        import readline
    except ImportError:
        yield
        return

    old_completer = readline.get_completer()
    old_delims = readline.get_completer_delims()

    def _complete(text: str, state: int) -> str | None:
        cleaned = text.lstrip("./")
        base_dir = cwd / cleaned if (cwd / cleaned).is_dir() else (cwd / cleaned).parent
        prefix = "" if (cwd / cleaned).is_dir() else Path(cleaned).name
        if not base_dir.is_dir():
            return None
        matches: list[str] = []
        try:
            for child in sorted(base_dir.iterdir()):
                if child.name in _SKIP_DIRS:
                    continue
                if child.name.startswith(prefix):
                    rel = child.relative_to(cwd).as_posix()
                    matches.append(f"{rel}/" if child.is_dir() else rel)
        except OSError:
            return None
        return matches[state] if state < len(matches) else None

    try:
        readline.set_completer_delims(" \t\n;")
        readline.set_completer(_complete)
        try:
            readline.parse_and_bind("tab: complete")
        except Exception:
            pass
        yield
    finally:
        readline.set_completer(old_completer)
        readline.set_completer_delims(old_delims)


def _parse_number_selection(raw: str, max_idx: int) -> list[int]:
    indices: list[int] = []
    for part in raw.split(","):
        tok = part.strip()
        if tok.isdigit():
            num = int(tok)
            if 1 <= num <= max_idx and num not in indices:
                indices.append(num)
    return indices


def _prompt_required(
    prompt: str,
    *,
    default: str | None,
    input_fn: InputFn,
    output_fn: OutputFn,
) -> str:
    if default and default.strip():
        return default.strip()
    while True:
        val = input_fn(prompt).strip()
        if val:
            return val
        output_fn("  (required — please enter a non-empty value)")


def run_decision_wizard(
    cwd: Path,
    specs: list[SpecRecord],
    *,
    initial_choice: str | None = None,
    initial_reason: str | None = None,
    initial_rejected: list[str] | None = None,
    initial_specs: list[str] | None = None,
    initial_scope: list[str] | None = None,
    input_fn: InputFn | None = None,
    output_fn: OutputFn | None = None,
    enable_readline: bool = True,
) -> WizardDecisionInput:
    """Interactively collect architectural decision fields with `?keyword` file search and live preview."""
    read_input: InputFn = input_fn if input_fn is not None else input
    write_output: OutputFn = output_fn if output_fn is not None else print
    input_fn = read_input
    output_fn = write_output
    output_fn("Interactive Architectural Decision Wizard (Ctrl+C to cancel)")
    output_fn("-------------------------------------------------------------")

    choice = _prompt_required(
        "Choice (what was decided): ",
        default=initial_choice,
        input_fn=input_fn,
        output_fn=output_fn,
    )

    if initial_rejected is not None and initial_rejected:
        rejected = list(initial_rejected)
    else:
        raw_rej = input_fn("Rejected alternatives (comma-separated, optional): ").strip()
        rejected = [r.strip() for r in raw_rej.split(",") if r.strip()] if raw_rej else []

    reason = _prompt_required(
        "Reason (why this choice wins over alternatives): ",
        default=initial_reason,
        input_fn=input_fn,
        output_fn=output_fn,
    )

    if initial_specs:
        linked_specs = list(initial_specs)
    else:
        if specs:
            hint_ids = ", ".join(s.id for s in specs[-8:])
            output_fn(f"  Available specs (recent): {hint_ids}")
        raw_specs = input_fn(
            "Affected spec IDs (comma-separated, ?keyword to search, or Enter for repo-wide): "
        ).strip()
        if raw_specs.startswith("?"):
            q = raw_specs[1:].strip().lower()
            found_specs = [s for s in specs if not q or q in s.id.lower() or q in s.title.lower()]
            if found_specs:
                for idx, sp in enumerate(found_specs[:15], start=1):
                    output_fn(f"    [{idx}] {sp.id} — {sp.title}")
                pick = input_fn("  Select spec number(s) (e.g. 1,2 or Enter to skip): ").strip()
                picked_idxs = _parse_number_selection(pick, min(len(found_specs), 15))
                linked_specs = [found_specs[i - 1].id for i in picked_idxs]
            else:
                output_fn("  No specs matched that keyword.")
                linked_specs = []
        else:
            linked_specs = (
                [s.strip() for s in raw_specs.split(",") if s.strip()] if raw_specs else []
            )

    scopes: list[str] = list(initial_scope or [])
    output_fn(
        "Scope paths/globs (type a path/glob, '?keyword' to search repo files, or Enter when done):"
    )
    with _posix_path_readline_completer(cwd, enabled=enable_readline):
        while True:
            raw_scope = input_fn("  Scope> ").strip()
            if not raw_scope:
                break
            if raw_scope.startswith("?"):
                q = raw_scope[1:].strip()
                candidates = search_repo_paths(cwd, q, limit=20)
                if not candidates:
                    output_fn(f"  No repository files matched '{q}'.")
                    continue
                for idx, cand in enumerate(candidates, start=1):
                    output_fn(f"    [{idx}] {cand}")
                pick = input_fn("  Select number(s) (e.g. 1,3 or Enter to cancel search): ").strip()
                chosen_idxs = _parse_number_selection(pick, len(candidates))
                for idx in chosen_idxs:
                    pat = candidates[idx - 1]
                    if pat not in scopes:
                        scopes.append(pat)
                        matched = find_matching_repo_files([pat], cwd)
                        preview = ", ".join(matched[:3])
                        extra = f" (+{len(matched) - 3} more)" if len(matched) > 3 else ""
                        output_fn(
                            f"  ✓ Added '{pat}' — matches {len(matched)} file(s): {preview}{extra}"
                        )
                continue

            matched = find_matching_repo_files([raw_scope], cwd)
            if matched:
                if raw_scope not in scopes:
                    scopes.append(raw_scope)
                preview = ", ".join(matched[:3])
                extra = f" (+{len(matched) - 3} more)" if len(matched) > 3 else ""
                output_fn(f"  ✓ Matches {len(matched)} file(s): {preview}{extra}")
            else:
                keep = input_fn(
                    f"  ⚠ '{raw_scope}' matches 0 repository files — keep anyway? [y/N]: "
                ).strip()
                if keep.lower() in ("y", "yes"):
                    if raw_scope not in scopes:
                        scopes.append(raw_scope)
                    output_fn(f"  Kept '{raw_scope}'.")
                else:
                    output_fn(f"  Discarded '{raw_scope}'.")

    output_fn("")
    output_fn("Summary:")
    output_fn(f"  Choice:   {choice}")
    if rejected:
        output_fn(f"  Rejected: {', '.join(rejected)}")
    output_fn(f"  Reason:   {reason}")
    output_fn(f"  Specs:    {', '.join(linked_specs) if linked_specs else '(repo-wide)'}")
    output_fn(f"  Scope:    {', '.join(scopes) if scopes else '(repo-wide)'}")
    confirm_raw = input_fn("Create this decision? [Y/n]: ").strip().lower()
    confirmed = confirm_raw in ("", "y", "yes")

    return WizardDecisionInput(
        choice=choice,
        reason=reason,
        rejected=rejected,
        specs=linked_specs,
        scope=scopes,
        confirmed=confirmed,
    )
