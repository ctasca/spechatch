"""Zero-dependency shell autocompletion generator (zsh, bash, fish, powershell) for spechatch."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

from spechatch.config_ops import list_config_schema_keys
from spechatch.i18n import SUPPORTED_LOCALES
from spechatch.sandbox import SANDBOX_ADAPTERS

SUPPORTED_SHELLS: tuple[str, ...] = ("zsh", "bash", "fish", "powershell")

_DEFAULT_SPEC_KINDS: tuple[str, ...] = (
    "spec",
    "epic",
    "bugfix",
    "hotfix",
    "brainstorm",
    "nice-to-have",
    "code-review",
)

_FILE_OPTIONS: frozenset[str] = frozenset(
    {"--config", "--template", "--output", "--junit", "--file", "--scope"}
)
_DIR_OPTIONS: frozenset[str] = frozenset({"--dir"})
_SPEC_ID_OPTIONS: frozenset[str] = frozenset({"--spec", "--specs"})
_EPIC_ID_OPTIONS: frozenset[str] = frozenset({"--epic"})
_DECISION_ID_OPTIONS: frozenset[str] = frozenset({"--by"})
_SPEC_ID_COMMANDS: frozenset[str] = frozenset(
    {"approve", "claim", "clarify", "inspect", "promote", "revise", "step", "understand"}
)


class CompletionError(Exception):
    """Raised when a shell completion script cannot be generated or installed."""


@dataclass(frozen=True)
class OptionSpec:
    """Normalized representation of a CLI flag/option."""

    flags: tuple[str, ...]
    help_text: str
    takes_value: bool
    choices: tuple[str, ...] = ()
    value_kind: str = "string"  # "string" | "choices" | "file" | "dir" | "spec_id" | "epic_id"


@dataclass(frozen=True)
class CommandSpec:
    """Normalized representation of a CLI command or nested subcommand."""

    name: str
    help_text: str
    options: tuple[OptionSpec, ...] = ()
    subcommands: tuple[CommandSpec, ...] = ()
    positional_kind: str = (
        "none"  # "none" | "command" | "kind" | "spec_id" | "epic_id" | "test" | "shell"
    )
    positional_choices: tuple[str, ...] = ()
    positional_multi: bool = False


@dataclass
class _ParserTree:
    global_options: tuple[OptionSpec, ...] = ()
    commands: tuple[CommandSpec, ...] = ()
    all_command_names: tuple[str, ...] = field(default_factory=tuple)


def _clean_help(text: str | None) -> str:
    if not text or text == argparse.SUPPRESS:
        return ""
    return " ".join(text.split())


def _extract_options(
    parser: argparse.ArgumentParser,
    *,
    parent_name: str = "",
) -> tuple[OptionSpec, ...]:
    options: list[OptionSpec] = []
    for action in parser._actions:
        if not action.option_strings:
            continue
        if any(opt in ("-h", "--help") for opt in action.option_strings):
            continue
        flags = tuple(action.option_strings)
        takes_value = action.nargs != 0
        raw_choices = tuple(str(c) for c in action.choices) if action.choices else ()

        # Enrich --lang / --locale with SUPPORTED_LOCALES choices even when argparse accepts free string
        if ("--lang" in flags or "--locale" in flags) and not raw_choices:
            raw_choices = tuple(SUPPORTED_LOCALES)
        # Enrich `spechatch sandbox compile|sync --target` with built-in sandbox targets
        if "--target" in flags and not raw_choices and parent_name == "sandbox":
            raw_choices = tuple(SANDBOX_ADAPTERS.keys())

        value_kind = "string"
        if not takes_value:
            value_kind = "none"
        elif raw_choices:
            value_kind = "choices"
        elif any(f in _DIR_OPTIONS for f in flags):
            value_kind = "dir"
        elif any(f in _FILE_OPTIONS for f in flags):
            value_kind = "file"
        elif any(f in _SPEC_ID_OPTIONS for f in flags):
            value_kind = "spec_id"
        elif any(f in _EPIC_ID_OPTIONS for f in flags):
            value_kind = "epic_id"
        elif any(f in _DECISION_ID_OPTIONS for f in flags):
            value_kind = "decision_id"

        options.append(
            OptionSpec(
                flags=flags,
                help_text=_clean_help(action.help),
                takes_value=takes_value,
                choices=raw_choices,
                value_kind=value_kind,
            )
        )
    return tuple(options)


def _extract_subcommands(
    parser: argparse.ArgumentParser,
    parent_name: str = "",
) -> tuple[CommandSpec, ...]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction) and isinstance(action.choices, dict):
            help_map = {item.dest: _clean_help(item.help) for item in action._choices_actions}
            specs: list[CommandSpec] = []
            for name in sorted(action.choices.keys()):
                sub = action.choices[name]
                if not isinstance(sub, argparse.ArgumentParser):
                    continue
                nested = _extract_subcommands(sub, parent_name=name)
                pos_kind = "none"
                pos_choices: tuple[str, ...] = ()

                if parent_name == "epic" and name in ("status", "next"):
                    pos_kind = "epic_id"
                elif parent_name == "config" and name in (
                    "get",
                    "set",
                    "add",
                    "remove",
                    "unset",
                ):
                    pos_kind = "config_key"
                    pos_choices = tuple(list_config_schema_keys())
                elif parent_name == "decisions" and name in ("show", "supersede", "deprecate"):
                    pos_kind = "decision_id"
                elif parent_name == "decisions" and name == "add":
                    pos_kind = "spec_id"
                elif not parent_name:
                    if name == "man":
                        pos_kind = "command"
                    elif name == "new":
                        pos_kind = "kind"
                        pos_choices = _DEFAULT_SPEC_KINDS
                    elif name == "test":
                        pos_kind = "test"
                        pos_choices = ("run", "ingest")
                    elif name == "completion":
                        pos_kind = "shell"
                        pos_choices = SUPPORTED_SHELLS
                    elif name in _SPEC_ID_COMMANDS:
                        pos_kind = "spec_id"

                pos_multi = False
                if pos_kind == "spec_id":
                    for sub_action in sub._actions:
                        if not sub_action.option_strings and sub_action.dest == "spec_id":
                            pos_multi = sub_action.nargs in ("+", "*")
                            break

                specs.append(
                    CommandSpec(
                        name=name,
                        help_text=help_map.get(name, ""),
                        options=_extract_options(sub, parent_name=parent_name),
                        subcommands=nested,
                        positional_kind=pos_kind,
                        positional_choices=pos_choices,
                        positional_multi=pos_multi,
                    )
                )
            return tuple(specs)
    return ()


def _introspect_parser(parser: argparse.ArgumentParser) -> _ParserTree:
    global_opts = _extract_options(parser)
    commands = _extract_subcommands(parser)
    all_names = tuple(cmd.name for cmd in commands)
    return _ParserTree(
        global_options=global_opts,
        commands=commands,
        all_command_names=all_names,
    )


def _sh_single_quote(text: str) -> str:
    return text.replace("'", "'\\''")


def _zsh_escape_desc(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("'", "'\\''")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace(":", "\\:")
    )


def _zsh_option_spec(opt: OptionSpec) -> str:
    flag = opt.flags[-1]
    desc = _zsh_escape_desc(opt.help_text or flag)
    if not opt.takes_value:
        return f"'{flag}[{desc}]'"
    if opt.value_kind == "choices":
        choices_str = " ".join(opt.choices)
        return f"'{flag}[{desc}]:value:({choices_str})'"
    if opt.value_kind == "dir":
        return f"'{flag}[{desc}]:directory:_files -/'"
    if opt.value_kind == "file":
        return f"'{flag}[{desc}]:file:_files'"
    if opt.value_kind == "spec_id":
        return f"'{flag}[{desc}]:spec_id:_spechatch_spec_ids'"
    if opt.value_kind == "epic_id":
        return f"'{flag}[{desc}]:epic_id:_spechatch_epic_ids'"
    if opt.value_kind == "decision_id":
        return f"'{flag}[{desc}]:decision_id:_spechatch_decision_ids'"
    return f"'{flag}[{desc}]:value:'"


def _render_zsh(tree: _ParserTree) -> str:
    lines: list[str] = [
        "#compdef spechatch",
        "# Generated by 'spechatch completion zsh'. Do not edit by hand.",
        "",
        "_spechatch_spec_ids() {",
        "    local -a ids",
        "    if [[ -d specs ]]; then",
        "        local entry base id",
        "        for entry in specs/*(N) specs/*/*(N); do",
        "            base=${entry:t}",
        "            if [[ $base =~ '^((E-|BUG-|HF-|BS-|NTH-|CR-)?[0-9]{4,6}|DRAFT-[0-9]{8}-[a-z0-9-]+)' ]]; then",
        "                id=${match[1]}",
        '                ids+=("$id")',
        "            fi",
        "        done",
        "    fi",
        "    ids=(${(ou)ids})",
        "    (( ${#ids} )) && _describe 'spec id' ids",
        "}",
        "",
        "_spechatch_epic_ids() {",
        "    local -a ids",
        "    if [[ -d specs/epics ]]; then",
        "        local entry base",
        "        for entry in specs/epics/*(N); do",
        "            base=${entry:t}",
        "            if [[ $base =~ '^(E-[0-9]{4,6})' ]]; then",
        '                ids+=("${match[1]}")',
        "            fi",
        "        done",
        "    fi",
        "    ids=(${(ou)ids})",
        "    (( ${#ids} )) && _describe 'epic id' ids",
        "}",
        "",
        "_spechatch_decision_ids() {",
        "    local -a ids",
        "    if [[ -d specs/decisions ]]; then",
        "        local entry base",
        "        for entry in specs/decisions/*.md(N); do",
        "            base=${entry:t}",
        "            if [[ $base =~ '^([A-Z]+-[0-9]{4,6})' ]]; then",
        '                ids+=("${match[1]}")',
        "            fi",
        "        done",
        "    fi",
        "    ids=(${(ou)ids})",
        "    (( ${#ids} )) && _describe 'decision id' ids",
        "}",
        "",
        "_spechatch() {",
        "    local context state state_descr line",
        "    typeset -A opt_args",
        "",
        "    local -a commands",
        "    commands=(",
    ]
    for cmd in tree.commands:
        desc = _sh_single_quote(cmd.help_text.replace(":", "\\:"))
        lines.append(f"        '{cmd.name}:{desc}'")
    lines.extend(
        [
            "    )",
            "",
            "    _arguments -C \\",
        ]
    )
    for opt in tree.global_options:
        lines.append(f"        {_zsh_option_spec(opt)} \\")
    lines.extend(
        [
            "        '1:command:->command' \\",
            "        '*::arg:->args'",
            "",
            "    case $state in",
            "        command)",
            "            _describe -t commands 'spechatch command' commands",
            "            ;;",
            "        args)",
            "            case $words[1] in",
        ]
    )

    all_cmds_str = " ".join(tree.all_command_names)
    for cmd in tree.commands:
        lines.append(f"                {cmd.name})")
        if cmd.subcommands:
            lines.append("                    local -a subcommands")
            lines.append("                    subcommands=(")
            for sub in cmd.subcommands:
                sdesc = _sh_single_quote(sub.help_text.replace(":", "\\:"))
                lines.append(f"                        '{sub.name}:{sdesc}'")
            lines.append("                    )")
            lines.append("                    _arguments -C \\")
            lines.append("                        '1:subcommand:->subcmd' \\")
            lines.append("                        '*::subarg:->subargs'")
            lines.append("                    case $state in")
            lines.append("                        subcmd)")
            lines.append(
                f"                            _describe -t subcommands '{cmd.name} subcommand' subcommands"
            )
            lines.append("                            ;;")
            lines.append("                        subargs)")
            lines.append("                            case $words[1] in")
            for sub in cmd.subcommands:
                lines.append(f"                                {sub.name})")
                if sub.subcommands:
                    lines.append("                                    local -a subsubcommands")
                    lines.append("                                    subsubcommands=(")
                    for subsub in sub.subcommands:
                        ssdesc = _sh_single_quote(subsub.help_text.replace(":", "\\:"))
                        lines.append(
                            f"                                        '{subsub.name}:{ssdesc}'"
                        )
                    lines.append("                                    )")
                    lines.append("                                    _arguments -C \\")
                    lines.append(
                        "                                        '1:action:->subsubcmd' \\"
                    )
                    lines.append(
                        "                                        '*::subsubarg:->subsubargs'"
                    )
                    lines.append("                                    case $state in")
                    lines.append("                                        subsubcmd)")
                    lines.append(
                        f"                                            _describe -t subsubcommands '{cmd.name} {sub.name} action' subsubcommands"
                    )
                    lines.append("                                            ;;")
                    lines.append("                                        subsubargs)")
                    lines.append("                                            case $words[1] in")
                    for subsub in sub.subcommands:
                        lines.append(
                            f"                                                {subsub.name})"
                        )
                        ss_specs = [_zsh_option_spec(o) for o in subsub.options]
                        if ss_specs:
                            lines.append(
                                "                                                    _arguments \\"
                            )
                            for idx, spec in enumerate(ss_specs):
                                suffix = " \\" if idx < len(ss_specs) - 1 else ""
                                lines.append(
                                    f"                                                        {spec}{suffix}"
                                )
                        else:
                            lines.append(
                                "                                                    _arguments"
                            )
                        lines.append("                                                    ;;")
                    lines.append("                                            esac")
                    lines.append("                                            ;;")
                    lines.append("                                    esac")
                else:
                    arg_specs = [_zsh_option_spec(o) for o in sub.options]
                    if sub.positional_kind == "epic_id":
                        arg_specs.append("'1:epic_id:_spechatch_epic_ids'")
                    elif sub.positional_kind == "config_key":
                        cfg_keys_str = " ".join(sub.positional_choices)
                        arg_specs.append(f"'1:key:({cfg_keys_str})'")
                    elif sub.positional_kind == "decision_id":
                        arg_specs.append("'1:decision_id:_spechatch_decision_ids'")
                    elif sub.positional_kind == "spec_id":
                        arg_specs.append("'1:spec_id:_spechatch_spec_ids'")
                    if arg_specs:
                        lines.append("                                    _arguments \\")
                        for idx, spec in enumerate(arg_specs):
                            suffix = " \\" if idx < len(arg_specs) - 1 else ""
                            lines.append(f"                                        {spec}{suffix}")
                    else:
                        lines.append("                                    _arguments")
                lines.append("                                    ;;")
            lines.append("                            esac")
            lines.append("                            ;;")
            lines.append("                    esac")
        else:
            arg_specs = [_zsh_option_spec(o) for o in cmd.options]
            if cmd.positional_kind == "command":
                arg_specs.append(f"'1:command:({all_cmds_str})'")
            elif cmd.positional_kind == "kind":
                kinds_str = " ".join(cmd.positional_choices)
                arg_specs.append(f"'1:kind:({kinds_str})'")
            elif cmd.positional_kind == "shell":
                shells_str = " ".join(cmd.positional_choices)
                arg_specs.append(f"'1:shell:({shells_str})'")
            elif cmd.positional_kind == "spec_id":
                if cmd.positional_multi:
                    arg_specs.append("'*:spec_id:_spechatch_spec_ids'")
                else:
                    arg_specs.append("'1:spec_id:_spechatch_spec_ids'")
            elif cmd.positional_kind == "test":
                arg_specs.append("'1:target:(run ingest)'")

            if arg_specs:
                lines.append("                    _arguments \\")
                for idx, spec in enumerate(arg_specs):
                    suffix = " \\" if idx < len(arg_specs) - 1 else ""
                    lines.append(f"                        {spec}{suffix}")
            else:
                lines.append("                    _arguments")
        lines.append("                    ;;")

    lines.extend(
        [
            "            esac",
            "            ;;",
            "    esac",
            "}",
            "",
            'if [[ "${zsh_eval_context[-1]}" == "loadautofunc" ]]; then',
            '    _spechatch "$@"',
            "else",
            "    compdef _spechatch spechatch",
            "fi",
            "",
        ]
    )
    return "\n".join(lines)


def _render_bash(tree: _ParserTree) -> str:
    global_flags = " ".join(flag for opt in tree.global_options for flag in opt.flags)
    top_commands = " ".join(tree.all_command_names)
    locales_str = " ".join(SUPPORTED_LOCALES)

    lines: list[str] = [
        "# Generated by 'spechatch completion bash'. Do not edit by hand.",
        "",
        "_spechatch_spec_ids() {",
        "    if [[ -d specs ]]; then",
        "        local entry base",
        "        for entry in specs/* specs/*/*; do",
        '            [[ -e "$entry" ]] || continue',
        '            base="${entry##*/}"',
        "            if [[ $base =~ ^((E-|BUG-|HF-|BS-|NTH-|CR-)?[0-9]{4,6}|DRAFT-[0-9]{8}-[a-z0-9-]+) ]]; then",
        '                printf "%s\\n" "${BASH_REMATCH[1]}"',
        "            fi",
        "        done | sort -u",
        "    fi",
        "}",
        "",
        "_spechatch_epic_ids() {",
        "    if [[ -d specs/epics ]]; then",
        "        local entry base",
        "        for entry in specs/epics/*; do",
        '            [[ -e "$entry" ]] || continue',
        '            base="${entry##*/}"',
        "            if [[ $base =~ ^(E-[0-9]{4,6}) ]]; then",
        '                printf "%s\\n" "${BASH_REMATCH[1]}"',
        "            fi",
        "        done | sort -u",
        "    fi",
        "}",
        "",
        "_spechatch_decision_ids() {",
        "    if [[ -d specs/decisions ]]; then",
        "        local entry base",
        "        for entry in specs/decisions/*.md; do",
        '            [[ -e "$entry" ]] || continue',
        '            base="${entry##*/}"',
        "            if [[ $base =~ ^([A-Z]+-[0-9]{4,6}) ]]; then",
        '                printf "%s\\n" "${BASH_REMATCH[1]}"',
        "            fi",
        "        done | sort -u",
        "    fi",
        "}",
        "",
        "_spechatch() {",
        "    local cur prev words cword",
        '    cur="${COMP_WORDS[COMP_CWORD]}"',
        '    prev="${COMP_WORDS[COMP_CWORD-1]}"',
        "",
        '    case "$prev" in',
        "        --config|--template|--output|--junit|--file|--scope)",
        '            COMPREPLY=( $(compgen -f -- "$cur") )',
        "            return 0",
        "            ;;",
        "        --dir)",
        '            COMPREPLY=( $(compgen -d -- "$cur") )',
        "            return 0",
        "            ;;",
        "        --lang)",
        f'            COMPREPLY=( $(compgen -W "{locales_str}" -- "$cur") )',
        "            return 0",
        "            ;;",
        "        --phase)",
        '            COMPREPLY=( $(compgen -W "specify clarify plan tasks implement" -- "$cur") )',
        "            return 0",
        "            ;;",
        "        --transport)",
        '            COMPREPLY=( $(compgen -W "stdio streamable-http" -- "$cur") )',
        "            return 0",
        "            ;;",
        "        --spec|--specs)",
        '            COMPREPLY=( $(compgen -W "$(_spechatch_spec_ids)" -- "$cur") )',
        "            return 0",
        "            ;;",
        "        --epic)",
        '            COMPREPLY=( $(compgen -W "$(_spechatch_epic_ids)" -- "$cur") )',
        "            return 0",
        "            ;;",
        "        --by)",
        '            COMPREPLY=( $(compgen -W "$(_spechatch_decision_ids)" -- "$cur") )',
        "            return 0",
        "            ;;",
        "    esac",
        "",
        '    local cmd="" subcmd="" i=1',
        "    while (( i < COMP_CWORD )); do",
        '        local w="${COMP_WORDS[i]}"',
        '        if [[ "$w" == --config || "$w" == --lang ]]; then',
        "            (( i += 2 ))",
        "            continue",
        "        fi",
        '        if [[ "$w" != -* ]]; then',
        '            if [[ -z "$cmd" ]]; then',
        '                cmd="$w"',
        '            elif [[ -z "$subcmd" ]]; then',
        '                subcmd="$w"',
        "                break",
        "            fi",
        "        fi",
        "        (( i++ ))",
        "    done",
        "",
        '    if [[ -z "$cmd" ]]; then',
        '        if [[ "$cur" == -* ]]; then',
        f'            COMPREPLY=( $(compgen -W "{global_flags} --help" -- "$cur") )',
        "        else",
        f'            COMPREPLY=( $(compgen -W "{top_commands}" -- "$cur") )',
        "        fi",
        "        return 0",
        "    fi",
        "",
        '    case "$cmd" in',
    ]

    for cmd in tree.commands:
        lines.append(f"        {cmd.name})")
        if cmd.subcommands:
            sub_names = " ".join(sub.name for sub in cmd.subcommands)
            lines.append('            if [[ -z "$subcmd" ]]; then')
            lines.append(f'                COMPREPLY=( $(compgen -W "{sub_names}" -- "$cur") )')
            lines.append("                return 0")
            lines.append("            fi")
            lines.append('            case "$subcmd" in')
            for sub in cmd.subcommands:
                sflags = " ".join(f for o in sub.options for f in o.flags)
                lines.append(f"                {sub.name})")
                if sub.positional_kind == "epic_id":
                    lines.append('                    if [[ "$cur" == -* ]]; then')
                    lines.append(
                        f'                        COMPREPLY=( $(compgen -W "{sflags} --help" -- "$cur") )'
                    )
                    lines.append("                    else")
                    lines.append(
                        '                        COMPREPLY=( $(compgen -W "$(_spechatch_epic_ids)" -- "$cur") )'
                    )
                    lines.append("                    fi")
                elif sub.positional_kind == "config_key":
                    cfg_keys_str = " ".join(sub.positional_choices)
                    lines.append('                    if [[ "$cur" == -* ]]; then')
                    lines.append(
                        f'                        COMPREPLY=( $(compgen -W "{sflags} --help" -- "$cur") )'
                    )
                    lines.append("                    else")
                    lines.append(
                        f'                        COMPREPLY=( $(compgen -W "{cfg_keys_str}" -- "$cur") )'
                    )
                    lines.append("                    fi")
                elif sub.positional_kind == "decision_id":
                    lines.append('                    if [[ "$cur" == -* ]]; then')
                    lines.append(
                        f'                        COMPREPLY=( $(compgen -W "{sflags} --help" -- "$cur") )'
                    )
                    lines.append("                    else")
                    lines.append(
                        '                        COMPREPLY=( $(compgen -W "$(_spechatch_decision_ids)" -- "$cur") )'
                    )
                    lines.append("                    fi")
                elif sub.positional_kind == "spec_id":
                    lines.append('                    if [[ "$cur" == -* ]]; then')
                    lines.append(
                        f'                        COMPREPLY=( $(compgen -W "{sflags} --help" -- "$cur") )'
                    )
                    lines.append("                    else")
                    lines.append(
                        '                        COMPREPLY=( $(compgen -W "$(_spechatch_spec_ids)" -- "$cur") )'
                    )
                    lines.append("                    fi")
                else:
                    choice_opts = [o for o in sub.options if o.value_kind == "choices"]
                    if choice_opts:
                        for idx_opt, c_opt in enumerate(choice_opts):
                            kw = "if" if idx_opt == 0 else "elif"
                            flag_cond = " || ".join(
                                f'[[ "$prev" == "{fl}" ]]' for fl in c_opt.flags
                            )
                            c_vals = " ".join(c_opt.choices)
                            lines.append(f"                    {kw} {flag_cond}; then")
                            lines.append(
                                f'                        COMPREPLY=( $(compgen -W "{c_vals}" -- "$cur") )'
                            )
                        lines.append("                    else")
                        lines.append(
                            f'                        COMPREPLY=( $(compgen -W "{sflags} --help" -- "$cur") )'
                        )
                        lines.append("                    fi")
                    else:
                        lines.append(
                            f'                    COMPREPLY=( $(compgen -W "{sflags} --help" -- "$cur") )'
                        )
                lines.append("                    ;;")
            lines.append("            esac")
        else:
            cflags = " ".join(f for o in cmd.options for f in o.flags)
            if cmd.positional_kind == "command":
                lines.append('            if [[ "$cur" == -* ]]; then')
                lines.append(
                    f'                COMPREPLY=( $(compgen -W "{cflags} --help" -- "$cur") )'
                )
                lines.append("            else")
                lines.append(
                    f'                COMPREPLY=( $(compgen -W "{top_commands}" -- "$cur") )'
                )
                lines.append("            fi")
            elif cmd.positional_kind == "kind":
                kinds_str = " ".join(cmd.positional_choices)
                lines.append('            if [[ "$cur" == -* ]]; then')
                lines.append(
                    f'                COMPREPLY=( $(compgen -W "{cflags} --help" -- "$cur") )'
                )
                lines.append("            else")
                lines.append(f'                COMPREPLY=( $(compgen -W "{kinds_str}" -- "$cur") )')
                lines.append("            fi")
            elif cmd.positional_kind == "shell":
                shells_str = " ".join(cmd.positional_choices)
                lines.append('            if [[ "$cur" == -* ]]; then')
                lines.append(
                    f'                COMPREPLY=( $(compgen -W "{cflags} --help" -- "$cur") )'
                )
                lines.append("            else")
                lines.append(
                    f'                COMPREPLY=( $(compgen -W "{shells_str}" -- "$cur") )'
                )
                lines.append("            fi")
            elif cmd.positional_kind == "spec_id":
                lines.append('            if [[ "$cur" == -* ]]; then')
                lines.append(
                    f'                COMPREPLY=( $(compgen -W "{cflags} --help" -- "$cur") )'
                )
                lines.append("            else")
                lines.append(
                    '                COMPREPLY=( $(compgen -W "$(_spechatch_spec_ids)" -- "$cur") )'
                )
                lines.append("            fi")
            elif cmd.positional_kind == "test":
                lines.append('            if [[ "$cur" == -* ]]; then')
                lines.append(
                    f'                COMPREPLY=( $(compgen -W "{cflags} --help" -- "$cur") )'
                )
                lines.append("            else")
                lines.append(
                    '                COMPREPLY=( $(compgen -W "run ingest $(_spechatch_spec_ids)" -- "$cur") )'
                )
                lines.append("            fi")
            else:
                lines.append(f'            COMPREPLY=( $(compgen -W "{cflags} --help" -- "$cur") )')
        lines.append("            ;;")

    lines.extend(
        [
            "    esac",
            "    return 0",
            "}",
            "",
            "complete -F _spechatch spechatch",
            "",
        ]
    )
    return "\n".join(lines)


def _fish_option_line(opt: OptionSpec, condition: str) -> str:
    long_flag = opt.flags[-1].lstrip("-")
    desc = _sh_single_quote(opt.help_text or long_flag)
    parts = [f"complete -c spechatch -n '{condition}' -l {long_flag}"]
    if opt.takes_value:
        parts.append("-r")
    if opt.value_kind == "choices":
        parts.append(f"-a '{' '.join(opt.choices)}'")
    elif opt.value_kind in ("file", "dir"):
        parts.append("-F")
    elif opt.value_kind == "spec_id":
        parts.append("-a '(__spechatch_spec_ids)'")
    elif opt.value_kind == "epic_id":
        parts.append("-a '(__spechatch_epic_ids)'")
    elif opt.value_kind == "decision_id":
        parts.append("-a '(__spechatch_decision_ids)'")
    parts.append(f"-d '{desc}'")
    return " ".join(parts)


def _render_fish(tree: _ParserTree) -> str:
    lines: list[str] = [
        "# Generated by 'spechatch completion fish'. Do not edit by hand.",
        "",
        "function __spechatch_spec_ids",
        "    if test -d specs",
        "        for entry in specs/* specs/*/*",
        "            set -l base (basename $entry)",
        "            string match -r '^((?:E-|BUG-|HF-|BS-|NTH-|CR-)?[0-9]{4,6}|DRAFT-[0-9]{8}-[a-z0-9-]+)' -- $base | head -n 1",
        "        end | sort -u",
        "    end",
        "end",
        "",
        "function __spechatch_epic_ids",
        "    if test -d specs/epics",
        "        for entry in specs/epics/*",
        "            set -l base (basename $entry)",
        "            string match -r '^(E-[0-9]{4,6})' -- $base | head -n 1",
        "        end | sort -u",
        "    end",
        "end",
        "",
        "function __spechatch_decision_ids",
        "    if test -d specs/decisions",
        "        for entry in specs/decisions/*.md",
        "            set -l base (basename $entry)",
        "            string match -r '^([A-Z]+-[0-9]{4,6})' -- $base | head -n 1",
        "        end | sort -u",
        "    end",
        "end",
        "",
        "complete -c spechatch -f",
        "",
        "# Global options",
    ]
    for opt in tree.global_options:
        lines.append(_fish_option_line(opt, "__fish_use_subcommand"))

    lines.extend(["", "# Top-level commands"])
    for cmd in tree.commands:
        desc = _sh_single_quote(cmd.help_text or cmd.name)
        lines.append(
            f"complete -c spechatch -n '__fish_use_subcommand' -a '{cmd.name}' -d '{desc}'"
        )

    all_cmds_str = " ".join(tree.all_command_names)
    for cmd in tree.commands:
        lines.extend(["", f"# {cmd.name}"])
        if cmd.subcommands:
            sub_names = " ".join(sub.name for sub in cmd.subcommands)
            sub_guard = f"__fish_seen_subcommand_from {cmd.name}; and not __fish_seen_subcommand_from {sub_names}"
            for sub in cmd.subcommands:
                sdesc = _sh_single_quote(sub.help_text or sub.name)
                lines.append(f"complete -c spechatch -n '{sub_guard}' -a '{sub.name}' -d '{sdesc}'")
            for sub in cmd.subcommands:
                cond = f"__fish_seen_subcommand_from {cmd.name}; and __fish_seen_subcommand_from {sub.name}"
                for opt in sub.options:
                    lines.append(_fish_option_line(opt, cond))
                if sub.positional_kind == "epic_id":
                    lines.append(f"complete -c spechatch -n '{cond}' -a '(__spechatch_epic_ids)'")
                elif sub.positional_kind == "config_key":
                    lines.append(
                        f"complete -c spechatch -n '{cond}' -a '{' '.join(sub.positional_choices)}'"
                    )
                elif sub.positional_kind == "decision_id":
                    lines.append(
                        f"complete -c spechatch -n '{cond}' -a '(__spechatch_decision_ids)'"
                    )
                elif sub.positional_kind == "spec_id":
                    lines.append(f"complete -c spechatch -n '{cond}' -a '(__spechatch_spec_ids)'")
        else:
            cond = f"__fish_seen_subcommand_from {cmd.name}"
            for opt in cmd.options:
                lines.append(_fish_option_line(opt, cond))
            if cmd.positional_kind == "command":
                lines.append(f"complete -c spechatch -n '{cond}' -a '{all_cmds_str}'")
            elif cmd.positional_kind in ("kind", "shell"):
                lines.append(
                    f"complete -c spechatch -n '{cond}' -a '{' '.join(cmd.positional_choices)}'"
                )
            elif cmd.positional_kind == "spec_id":
                lines.append(f"complete -c spechatch -n '{cond}' -a '(__spechatch_spec_ids)'")
            elif cmd.positional_kind == "test":
                lines.append(
                    f"complete -c spechatch -n '{cond}' -a 'run ingest (__spechatch_spec_ids)'"
                )

    lines.append("")
    return "\n".join(lines)


def _ps_escape(text: str) -> str:
    return text.replace("'", "''")


def _ps_string_array(items: list[str] | tuple[str, ...]) -> str:
    if not items:
        return "@()"
    return "@(" + ", ".join(f"'{_ps_escape(item)}'" for item in items) + ")"


def _render_powershell(tree: _ParserTree) -> str:
    """Render a native zero-dependency PowerShell Register-ArgumentCompleter script."""
    lines: list[str] = [
        "# PowerShell completion for spechatch — generated by `spechatch completion powershell`",
        "# Load in your $PROFILE: . <path-to-spechatch.ps1>",
        "",
        "function _Get-SpechatchSpecIds {",
        "    if (-not (Test-Path -LiteralPath 'specs' -PathType Container)) { return @() }",
        "    $ids = [System.Collections.Generic.HashSet[string]]::new()",
        "    $rx = '^(E-[0-9]+|BUG-[0-9]+|HF-[0-9]+|BS-[0-9]+|NTH-[0-9]+|CR-[0-9]+|[0-9]{4,})'",
        "    Get-ChildItem -LiteralPath 'specs' -Recurse -Depth 2 -ErrorAction SilentlyContinue | ForEach-Object {",
        "        $base = if ($_.PSIsContainer) { $_.Name } else { $_.BaseName }",
        "        if ($base -match $rx) { [void]$ids.Add($Matches[1]) }",
        "    }",
        "    return ($ids | Sort-Object)",
        "}",
        "",
        "function _Get-SpechatchEpicIds {",
        "    return (_Get-SpechatchSpecIds | Where-Object { $_ -like 'E-*' })",
        "}",
        "",
        "function _Get-SpechatchDecisionIds {",
        "    if (-not (Test-Path -LiteralPath 'specs/decisions' -PathType Container)) { return @() }",
        "    $ids = [System.Collections.Generic.HashSet[string]]::new()",
        "    Get-ChildItem -LiteralPath 'specs/decisions' -Filter '*.md' -ErrorAction SilentlyContinue | ForEach-Object {",
        "        if ($_.BaseName -match '^([A-Z]+-[0-9]{4,6})') { [void]$ids.Add($Matches[1]) }",
        "    }",
        "    return ($ids | Sort-Object)",
        "}",
        "",
        "Register-ArgumentCompleter -Native -CommandName spechatch -ScriptBlock {",
        "    param($wordToComplete, $commandAst, $cursorPosition)",
        "    $tokens = @($commandAst.CommandElements | ForEach-Object { $_.Extent.Text })",
        "    $prev = if ($tokens.Count -ge 2) { $tokens[$tokens.Count - 1] } else { '' }",
        "    if ($wordToComplete -and $tokens.Count -ge 2 -and $tokens[$tokens.Count - 1] -eq $wordToComplete) {",
        "        $prev = if ($tokens.Count -ge 3) { $tokens[$tokens.Count - 2] } else { '' }",
        "    }",
        "",
        "    # Collect non-flag command words after 'spechatch'",
        "    $cmdPath = @()",
        "    for ($i = 1; $i -lt $tokens.Count; $i++) {",
        "        $tok = $tokens[$i]",
        "        if ($i -eq ($tokens.Count - 1) -and $wordToComplete -and $tok -eq $wordToComplete) { break }",
        "        if ($tok -like '-*') { continue }",
        "        $cmdPath += $tok",
        "        if ($cmdPath.Count -ge 2) { break }",
        "    }",
        "",
        "    $candidates = @()",
        "    if ($prev -eq '--spec' -or $prev -eq '--specs') {",
        "        $candidates = _Get-SpechatchSpecIds",
        "    } elseif ($prev -eq '--epic') {",
        "        $candidates = _Get-SpechatchEpicIds",
        "    } elseif ($prev -eq '--by') {",
        "        $candidates = _Get-SpechatchDecisionIds",
        "    } elseif ($prev -eq '--locale') {",
        f"        $candidates = {_ps_string_array(SUPPORTED_LOCALES)}",
    ]

    choice_flags: dict[str, list[str]] = {}
    all_opts = list(tree.global_options)
    for cmd in tree.commands:
        all_opts.extend(cmd.options)
        for sub in cmd.subcommands:
            all_opts.extend(sub.options)
    for opt in all_opts:
        if opt.choices:
            for fl in opt.flags:
                bucket = choice_flags.setdefault(fl, [])
                for c in opt.choices:
                    if c not in bucket:
                        bucket.append(c)

    for flag_name, vals in sorted(choice_flags.items()):
        if flag_name in ("--spec", "--epic", "--locale"):
            continue
        lines.append(f"    }} elseif ($prev -eq '{_ps_escape(flag_name)}') {{")
        lines.append(f"        $candidates = {_ps_string_array(vals)}")

    lines.extend(
        [
            "    } else {",
            "        $key = ($cmdPath -join ' ')",
            "        switch ($key) {",
        ]
    )

    top_names = sorted(cmd.name for cmd in tree.commands)
    top_flags = [f for opt in tree.global_options for f in opt.flags]
    lines.append("            '' {")
    lines.append(f"                $candidates = {_ps_string_array(top_names + top_flags)}")
    lines.append("            }")

    for cmd in sorted(tree.commands, key=lambda c: c.name):
        cmd_flags = [f for opt in cmd.options for f in opt.flags]
        sub_names = sorted(sub.name for sub in cmd.subcommands)
        lines.append(f"            '{_ps_escape(cmd.name)}' {{")
        if sub_names:
            lines.append(f"                $candidates = {_ps_string_array(sub_names + cmd_flags)}")
        elif cmd.positional_kind == "spec_id":
            if cmd.positional_multi:
                lines.append(
                    f"                if ($wordToComplete -like '-*') {{ $candidates = {_ps_string_array(cmd_flags)} }} else {{ $candidates = @(_Get-SpechatchSpecIds) }}"
                )
            else:
                lines.append(
                    f"                $candidates = @(_Get-SpechatchSpecIds) + {_ps_string_array(cmd_flags)}"
                )
        elif cmd.positional_kind == "epic_id":
            lines.append(
                f"                $candidates = @(_Get-SpechatchEpicIds) + {_ps_string_array(cmd_flags)}"
            )
        elif cmd.positional_kind == "kind":
            lines.append(
                f"                $candidates = {_ps_string_array(list(_DEFAULT_SPEC_KINDS) + cmd_flags)}"
            )
        elif cmd.positional_kind == "shell":
            lines.append(
                f"                $candidates = {_ps_string_array(list(SUPPORTED_SHELLS) + cmd_flags)}"
            )
        elif cmd.positional_kind == "test":
            lines.append(
                f"                $candidates = @('run', 'ingest') + @(_Get-SpechatchSpecIds) + {_ps_string_array(cmd_flags)}"
            )
        else:
            lines.append(f"                $candidates = {_ps_string_array(cmd_flags)}")
        lines.append("            }")

        for sub in sorted(cmd.subcommands, key=lambda s: s.name):
            sub_flags = [f for opt in sub.options for f in opt.flags]
            lines.append(f"            '{_ps_escape(cmd.name)} {_ps_escape(sub.name)}' {{")
            if sub.positional_kind == "spec_id":
                lines.append(
                    f"                $candidates = @(_Get-SpechatchSpecIds) + {_ps_string_array(sub_flags)}"
                )
            elif sub.positional_kind == "epic_id":
                lines.append(
                    f"                $candidates = @(_Get-SpechatchEpicIds) + {_ps_string_array(sub_flags)}"
                )
            elif sub.positional_kind == "config_key":
                lines.append(
                    f"                $candidates = {_ps_string_array(list(sub.positional_choices) + sub_flags)}"
                )
            elif sub.positional_kind == "decision_id":
                lines.append(
                    f"                $candidates = @(_Get-SpechatchDecisionIds) + {_ps_string_array(sub_flags)}"
                )
            else:
                lines.append(f"                $candidates = {_ps_string_array(sub_flags)}")
            lines.append("            }")

    lines.extend(
        [
            "            default {",
            "                if ($cmdPath.Count -ge 1) {",
            "                    $candidates = _Get-SpechatchSpecIds",
            "                }",
            "            }",
            "        }",
            "    }",
            "",
            '    $candidates | Where-Object { $_ -like "$wordToComplete*" } | ForEach-Object {',
            "        [System.Management.Automation.CompletionResult]::new($_, $_, 'ParameterValue', $_)",
            "    }",
            "}",
            "",
        ]
    )
    return "\n".join(lines)


def render_completion_script(parser: argparse.ArgumentParser, shell: str) -> str:
    """Render a native shell completion script for zsh, bash, fish, or powershell."""
    normalized = shell.strip().lower()
    if normalized not in SUPPORTED_SHELLS:
        raise CompletionError(
            f"Unsupported shell '{shell}'. Supported shells: {', '.join(SUPPORTED_SHELLS)}."
        )
    tree = _introspect_parser(parser)
    if normalized == "zsh":
        return _render_zsh(tree)
    if normalized == "bash":
        return _render_bash(tree)
    if normalized == "powershell":
        return _render_powershell(tree)
    return _render_fish(tree)


def default_completion_path(shell: str, target_dir: Path | None = None) -> Path:
    """Return the default installation path for a shell's completion script."""
    normalized = shell.strip().lower()
    if normalized not in SUPPORTED_SHELLS:
        raise CompletionError(
            f"Unsupported shell '{shell}'. Supported shells: {', '.join(SUPPORTED_SHELLS)}."
        )
    if normalized == "zsh":
        base = target_dir or (Path.home() / ".zsh" / "completions")
        return base / "_spechatch"
    if normalized == "bash":
        base = target_dir or (Path.home() / ".local" / "share" / "bash-completion" / "completions")
        return base / "spechatch"
    if normalized == "powershell":
        base = target_dir or (Path.home() / "Documents" / "PowerShell" / "Completions")
        return base / "spechatch.ps1"
    base = target_dir or (Path.home() / ".config" / "fish" / "completions")
    return base / "spechatch.fish"


def install_completion(
    parser: argparse.ArgumentParser,
    shell: str,
    *,
    target_dir: Path | None = None,
) -> Path:
    """Write the generated completion script into the target completion directory."""
    dest = default_completion_path(shell, target_dir=target_dir)
    script = render_completion_script(parser, shell)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(script, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise CompletionError(f"Failed to write completion script to {dest}: {exc}") from exc
    return dest


def completion_install_tip(shell: str, installed_path: Path) -> str:
    """Return a concise post-install activation hint for the given shell."""
    normalized = shell.strip().lower()
    if normalized == "zsh":
        return (
            f"Tip: ensure '{installed_path.parent}' is in your fpath before compinit in ~/.zshrc:\n"
            f'  fpath=("{installed_path.parent}" $fpath)\n'
            "  autoload -Uz compinit && compinit"
        )
    if normalized == "bash":
        return (
            "Tip: restart your bash session (or run 'source "
            f"{installed_path}') to activate completions."
        )
    if normalized == "powershell":
        return (
            "Tip: add the following line to your PowerShell $PROFILE (never modified automatically):\n"
            f'  . "{installed_path}"'
        )
    return (
        "Tip: fish loads completions from ~/.config/fish/completions automatically on next shell."
    )
