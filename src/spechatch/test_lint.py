"""Polyglot anti-fake-green static test linter (Python, JS/TS, Go, Rust, PHP).

Zero-dependency, offline-first static checks invoked by `spechatch verify --lint-tests`
(or `verify.lint_tests: true` in `spechatch.project.yml`) to catch empty test bodies,
trivial constant assertions, unconditional skips, and zero-assertion test functions.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import ClassVar, Literal

from pydantic import BaseModel

from spechatch.config import ProjectConfig
from spechatch.specs import SpecRecord

TestLintCode = Literal[
    "fake_green_empty_test",
    "fake_green_trivial_assert",
    "fake_green_unconditional_skip",
    "fake_green_no_assertions",
    "fake_green_syntax_error",
]


class TestLintFinding(BaseModel):
    """Single anti-fake-green finding emitted for a linked test file."""

    __test__: ClassVar[bool] = False

    code: TestLintCode
    message: str
    path: str
    line: int
    spec_id: str | None = None
    test_name: str | None = None


_OPT_OUT_RE = re.compile(r"spechatch:\s*(allow-no-assert|allow-fake-green)\b", re.IGNORECASE)

_PYTHON_EXTS: frozenset[str] = frozenset({".py"})
_JS_TS_EXTS: frozenset[str] = frozenset({".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"})
_GO_SUFFIX = "_test.go"
_RUST_EXTS: frozenset[str] = frozenset({".rs"})
_PHP_EXTS: frozenset[str] = frozenset({".php"})

_PYTHON_HELPER_ASSERT_RE = re.compile(
    r"(?:^|_)(?:assert|verify|check|expect)(?:$|_)|^assert[A-Z]",
    re.IGNORECASE,
)


def _normalize_rel(path_str: str) -> str:
    return path_str.replace("\\", "/").lstrip("./")


def _line_number_at(source: str, index: int) -> int:
    return source.count("\n", 0, index) + 1


def _has_opt_out(lines: list[str], start_line: int, end_line: int) -> bool:
    """Return True if any line in [start_line - 1, end_line] (1-indexed) carries an opt-out."""
    lo = max(0, start_line - 2)
    hi = min(len(lines), end_line)
    return any(_OPT_OUT_RE.search(lines[i]) for i in range(lo, hi))


# ---------------------------------------------------------------------------
# Python AST analyzer
# ---------------------------------------------------------------------------


def _is_docstring_stmt(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _is_empty_stmt(node: ast.stmt) -> bool:
    if isinstance(node, ast.Pass):
        return True
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return node.value.value is Ellipsis or isinstance(node.value.value, str)
    return False


def _is_trivial_truth_expr(expr: ast.expr) -> bool:
    if isinstance(expr, ast.Constant):
        return bool(expr.value)
    if (
        isinstance(expr, ast.UnaryOp)
        and isinstance(expr.op, ast.Not)
        and isinstance(expr.operand, ast.Constant)
    ):
        return not bool(expr.operand.value)
    return False


def _decorator_is_unconditional_skip(dec: ast.expr) -> bool:
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Attribute):
        if target.attr == "skip":
            return True
    elif isinstance(target, ast.Name) and target.id == "skip":
        return True
    return False


def _stmt_is_unguarded_pytest_skip(stmt: ast.stmt) -> bool:
    if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
        return False
    func = stmt.value.func
    if isinstance(func, ast.Attribute) and func.attr == "skip":
        if isinstance(func.value, ast.Name) and func.value.id == "pytest":
            return True
    return False


def _call_is_python_assertion(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Attribute):
        attr = func.attr
        if attr in {"raises", "warns", "fail", "approx"}:
            return True
        if attr.startswith("assert") or _PYTHON_HELPER_ASSERT_RE.search(attr):
            return True
    elif isinstance(func, ast.Name):
        if _PYTHON_HELPER_ASSERT_RE.search(func.id):
            return True
    return False


def _lint_python_source(
    source: str,
    rel_path: str,
    *,
    spec_id: str | None = None,
) -> list[TestLintFinding]:
    findings: list[TestLintFinding] = []
    lines = source.splitlines()
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        findings.append(
            TestLintFinding(
                code="fake_green_syntax_error",
                message=f"Unable to parse Python test file '{rel_path}': {exc.msg}",
                path=rel_path,
                line=exc.lineno or 1,
                spec_id=spec_id,
            )
        )
        return findings

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.name.startswith("test_"):
            continue
        end_line = node.end_lineno or node.lineno
        if _has_opt_out(lines, node.lineno, end_line):
            continue

        # 1. Unconditional skip decorator
        for dec in node.decorator_list:
            if _decorator_is_unconditional_skip(dec):
                findings.append(
                    TestLintFinding(
                        code="fake_green_unconditional_skip",
                        message=(
                            f"Test '{node.name}' in '{rel_path}:{node.lineno}' uses an "
                            "unconditional skip decorator (or add '# spechatch: allow-fake-green')."
                        ),
                        path=rel_path,
                        line=dec.lineno,
                        spec_id=spec_id,
                        test_name=node.name,
                    )
                )

        # 2. Empty test body (only pass / ... / docstring)
        non_empty = [stmt for stmt in node.body if not _is_empty_stmt(stmt)]
        if not non_empty:
            findings.append(
                TestLintFinding(
                    code="fake_green_empty_test",
                    message=(
                        f"Test '{node.name}' in '{rel_path}:{node.lineno}' has an empty body "
                        "(only pass/ellipsis/docstring)."
                    ),
                    path=rel_path,
                    line=node.lineno,
                    spec_id=spec_id,
                    test_name=node.name,
                )
            )
            continue

        # 3. Top-level unguarded pytest.skip(...)
        for stmt in node.body:
            if _stmt_is_unguarded_pytest_skip(stmt):
                findings.append(
                    TestLintFinding(
                        code="fake_green_unconditional_skip",
                        message=(
                            f"Test '{node.name}' in '{rel_path}:{stmt.lineno}' calls "
                            "pytest.skip() unconditionally (or add '# spechatch: allow-fake-green')."
                        ),
                        path=rel_path,
                        line=stmt.lineno,
                        spec_id=spec_id,
                        test_name=node.name,
                    )
                )

        # 4. Trivial constant assertions & assertion presence
        has_assertion = False
        for child in ast.walk(node):
            if isinstance(child, ast.Assert):
                has_assertion = True
                if _is_trivial_truth_expr(child.test):
                    findings.append(
                        TestLintFinding(
                            code="fake_green_trivial_assert",
                            message=(
                                f"Test '{node.name}' in '{rel_path}:{child.lineno}' contains a "
                                "trivial constant-truth assertion "
                                "(or add '# spechatch: allow-fake-green')."
                            ),
                            path=rel_path,
                            line=child.lineno,
                            spec_id=spec_id,
                            test_name=node.name,
                        )
                    )
            elif isinstance(child, ast.Call) and _call_is_python_assertion(child):
                has_assertion = True

        if not has_assertion:
            findings.append(
                TestLintFinding(
                    code="fake_green_no_assertions",
                    message=(
                        f"Test '{node.name}' in '{rel_path}:{node.lineno}' has no assertions "
                        "(add an assertion or '# spechatch: allow-no-assert')."
                    ),
                    path=rel_path,
                    line=node.lineno,
                    spec_id=spec_id,
                    test_name=node.name,
                )
            )

    return findings


# ---------------------------------------------------------------------------
# Brace-balanced block extraction & comment stripping for JS/TS, Go, Rust, PHP
# ---------------------------------------------------------------------------


def _extract_braced_block(source: str, open_brace_idx: int) -> tuple[str, int] | None:
    """Return (inner_body, close_brace_idx) for the `{...}` block starting at open_brace_idx."""
    n = len(source)
    if open_brace_idx >= n or source[open_brace_idx] != "{":
        return None
    depth = 0
    i = open_brace_idx
    in_str: str | None = None
    in_line_comment = False
    in_block_comment = False

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_str is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue

        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch in {'"', "'", "`"}:
            in_str = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[open_brace_idx + 1 : i], i
        i += 1
    return None


def _strip_c_comments(text: str) -> str:
    """Strip // and /* ... */ comments while preserving line count."""
    out: list[str] = []
    n = len(text)
    i = 0
    in_str: str | None = None
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_str is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in {'"', "'", "`"}:
            in_str = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i < n - 1 and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_braced_subblocks(body: str) -> str:
    """Remove inner `{...}` blocks so top-level unguarded skip checks ignore `if (...) { skip }`."""
    out: list[str] = []
    depth = 0
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out)


# ---------------------------------------------------------------------------
# JS / TS analyzer (Jest, Vitest, Mocha, Playwright)
# ---------------------------------------------------------------------------

_JS_SKIP_RE = re.compile(
    r"\b(?:(?:test|it|describe)\.skip|xit|xtest|xdescribe)\s*\(",
)
_JS_TEST_RE = re.compile(
    r"\b(?:test|it)\s*\(\s*(['\"`])(?P<name>[^'\"`\n]*)\1\s*,\s*(?:async\s*)?(?:function\s*\([^)]*\)|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)\s*\{",
)
_JS_TRIVIAL_RE = re.compile(
    r"\bexpect\s*\(\s*true\s*\)\s*\.\s*(?:toBe|toEqual|toStrictEqual)\s*\(\s*true\s*\)"
    r"|\bexpect\s*\(\s*1\s*\)\s*\.\s*(?:toBe|toEqual)\s*\(\s*1\s*\)"
    r"|\bassert(?:\.ok)?\s*\(\s*true\s*\)",
)
_JS_ASSERT_RE = re.compile(
    r"\b(?:expect|assert|should|verify|check)\s*[\.(]|\.(?:toBe|toEqual|toContain|toThrow|toHave|rejects|resolves)\b",
)


def _lint_js_ts_source(
    source: str,
    rel_path: str,
    *,
    spec_id: str | None = None,
) -> list[TestLintFinding]:
    findings: list[TestLintFinding] = []
    lines = source.splitlines()

    for m in _JS_SKIP_RE.finditer(source):
        ln = _line_number_at(source, m.start())
        if _has_opt_out(lines, ln, ln):
            continue
        findings.append(
            TestLintFinding(
                code="fake_green_unconditional_skip",
                message=(
                    f"Unconditional skipped test in '{rel_path}:{ln}' "
                    "(or add '// spechatch: allow-fake-green')."
                ),
                path=rel_path,
                line=ln,
                spec_id=spec_id,
            )
        )

    for m in _JS_TEST_RE.finditer(source):
        open_idx = m.end() - 1
        extracted = _extract_braced_block(source, open_idx)
        if extracted is None:
            continue
        raw_body, close_idx = extracted
        start_ln = _line_number_at(source, m.start())
        end_ln = _line_number_at(source, close_idx)
        if _has_opt_out(lines, start_ln, end_ln):
            continue

        name = m.group("name") or "<anonymous>"
        code_body = _strip_c_comments(raw_body).strip()
        if not code_body:
            findings.append(
                TestLintFinding(
                    code="fake_green_empty_test",
                    message=f"Test '{name}' in '{rel_path}:{start_ln}' has an empty body.",
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )
            continue

        for tm in _JS_TRIVIAL_RE.finditer(code_body):
            t_ln = start_ln + code_body.count("\n", 0, tm.start())
            findings.append(
                TestLintFinding(
                    code="fake_green_trivial_assert",
                    message=(
                        f"Test '{name}' in '{rel_path}:{t_ln}' contains a trivial "
                        "constant-truth assertion (or add '// spechatch: allow-fake-green')."
                    ),
                    path=rel_path,
                    line=t_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

        if not _JS_ASSERT_RE.search(code_body):
            findings.append(
                TestLintFinding(
                    code="fake_green_no_assertions",
                    message=(
                        f"Test '{name}' in '{rel_path}:{start_ln}' has no assertions "
                        "(add an assertion or '// spechatch: allow-no-assert')."
                    ),
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

    return findings


# ---------------------------------------------------------------------------
# Go analyzer (*_test.go)
# ---------------------------------------------------------------------------

_GO_TEST_RE = re.compile(r"\bfunc\s+(?P<name>Test\w+)\s*\([^)]*\*testing\.T\)\s*\{")
_GO_SKIP_RE = re.compile(r"\b\w+\.Skip(?:f|Now)?\s*\(")
_GO_TRIVIAL_RE = re.compile(
    r"\b(?:assert|require)\.True\s*\(\s*\w+\s*,\s*true\s*\)"
    r"|\b(?:assert|require)\.Equal\s*\(\s*\w+\s*,\s*1\s*,\s*1\s*\)",
)
_GO_ASSERT_RE = re.compile(
    r"\b\w+\.(?:Error|Errorf|Fatal|Fatalf|Fail|FailNow|Run)\s*\("
    r"|\b(?:assert|require|cmp)\.\w+\s*\("
    r"|\b(?:assert|verify|check)\w*\s*\(",
)


def _lint_go_source(
    source: str,
    rel_path: str,
    *,
    spec_id: str | None = None,
) -> list[TestLintFinding]:
    findings: list[TestLintFinding] = []
    lines = source.splitlines()

    for m in _GO_TEST_RE.finditer(source):
        open_idx = m.end() - 1
        extracted = _extract_braced_block(source, open_idx)
        if extracted is None:
            continue
        raw_body, close_idx = extracted
        start_ln = _line_number_at(source, m.start())
        end_ln = _line_number_at(source, close_idx)
        if _has_opt_out(lines, start_ln, end_ln):
            continue

        name = m.group("name")
        code_body = _strip_c_comments(raw_body).strip()
        if not code_body:
            findings.append(
                TestLintFinding(
                    code="fake_green_empty_test",
                    message=f"Go test '{name}' in '{rel_path}:{start_ln}' has an empty body.",
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )
            continue

        top_level = _strip_braced_subblocks(code_body)
        if _GO_SKIP_RE.search(top_level):
            findings.append(
                TestLintFinding(
                    code="fake_green_unconditional_skip",
                    message=(
                        f"Go test '{name}' in '{rel_path}:{start_ln}' calls t.Skip() "
                        "unconditionally (or add '// spechatch: allow-fake-green')."
                    ),
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

        for tm in _GO_TRIVIAL_RE.finditer(code_body):
            t_ln = start_ln + code_body.count("\n", 0, tm.start())
            findings.append(
                TestLintFinding(
                    code="fake_green_trivial_assert",
                    message=(
                        f"Go test '{name}' in '{rel_path}:{t_ln}' contains a trivial "
                        "constant-truth assertion (or add '// spechatch: allow-fake-green')."
                    ),
                    path=rel_path,
                    line=t_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

        if not _GO_ASSERT_RE.search(code_body):
            findings.append(
                TestLintFinding(
                    code="fake_green_no_assertions",
                    message=(
                        f"Go test '{name}' in '{rel_path}:{start_ln}' has no assertions "
                        "(add t.Error/t.Fatal/assert or '// spechatch: allow-no-assert')."
                    ),
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

    return findings


# ---------------------------------------------------------------------------
# Rust analyzer (*.rs)
# ---------------------------------------------------------------------------

_RUST_TEST_RE = re.compile(
    r"(?P<attrs>(?:#\[[^\]]+\]\s*)*#\[(?:[\w:]+::)?test[^\]]*\]\s*(?:#\[[^\]]+\]\s*)*)"
    r"(?:pub\s+)?(?:async\s+)?fn\s+(?P<name>[A-Za-z_]\w*)\s*\([^)]*\)(?:\s*->\s*[^\{]+)?\s*\{",
)
_RUST_TRIVIAL_RE = re.compile(
    r"\bassert!\s*\(\s*true\s*\)"
    r"|\bassert_eq!\s*\(\s*true\s*,\s*true\s*\)"
    r"|\bassert_eq!\s*\(\s*1\s*,\s*1\s*\)",
)
_RUST_ASSERT_RE = re.compile(
    r"\b(?:assert|assert_eq|assert_ne|debug_assert|debug_assert_eq|matches)!\s*\("
    r"|\b(?:assert|verify|check)\w*\s*\(",
)


def _lint_rust_source(
    source: str,
    rel_path: str,
    *,
    spec_id: str | None = None,
) -> list[TestLintFinding]:
    findings: list[TestLintFinding] = []
    lines = source.splitlines()

    for m in _RUST_TEST_RE.finditer(source):
        open_idx = m.end() - 1
        extracted = _extract_braced_block(source, open_idx)
        if extracted is None:
            continue
        raw_body, close_idx = extracted
        start_ln = _line_number_at(source, m.start())
        end_ln = _line_number_at(source, close_idx)
        if _has_opt_out(lines, start_ln, end_ln):
            continue

        attrs = m.group("attrs")
        name = m.group("name")

        if re.search(r"#\[ignore\b", attrs):
            findings.append(
                TestLintFinding(
                    code="fake_green_unconditional_skip",
                    message=(
                        f"Rust test '{name}' in '{rel_path}:{start_ln}' is marked #[ignore] "
                        "(or add '// spechatch: allow-fake-green')."
                    ),
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

        code_body = _strip_c_comments(raw_body).strip()
        if not code_body:
            findings.append(
                TestLintFinding(
                    code="fake_green_empty_test",
                    message=f"Rust test '{name}' in '{rel_path}:{start_ln}' has an empty body.",
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )
            continue

        for tm in _RUST_TRIVIAL_RE.finditer(code_body):
            t_ln = start_ln + code_body.count("\n", 0, tm.start())
            findings.append(
                TestLintFinding(
                    code="fake_green_trivial_assert",
                    message=(
                        f"Rust test '{name}' in '{rel_path}:{t_ln}' contains a trivial "
                        "constant-truth assertion (or add '// spechatch: allow-fake-green')."
                    ),
                    path=rel_path,
                    line=t_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

        has_should_panic = bool(re.search(r"#\[should_panic\b", attrs))
        if not has_should_panic and not _RUST_ASSERT_RE.search(code_body):
            findings.append(
                TestLintFinding(
                    code="fake_green_no_assertions",
                    message=(
                        f"Rust test '{name}' in '{rel_path}:{start_ln}' has no assertions "
                        "(add assert!/assert_eq! or '// spechatch: allow-no-assert')."
                    ),
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

    return findings


# ---------------------------------------------------------------------------
# PHP analyzer (PHPUnit & Pest)
# ---------------------------------------------------------------------------

_PHP_PHPUNIT_RE = re.compile(
    r"\bfunction\s+(?P<name>test\w+)\s*\([^)]*\)(?:\s*:\s*[\w\\|?]+)?\s*\{",
)
_PHP_PEST_RE = re.compile(
    r"\b(?:test|it)\s*\(\s*(['\"])(?P<name>[^'\"\n]*)\1\s*,\s*function\s*\([^)]*\)\s*\{",
)
_PHP_SKIP_RE = re.compile(r"\$this->markTestSkipped\s*\(|\bmarkTestSkipped\s*\(")
_PHP_TRIVIAL_RE = re.compile(
    r"\$this->assertTrue\s*\(\s*true\s*\)"
    r"|\bexpect\s*\(\s*true\s*\)\s*->\s*(?:toBeTrue|toBe)\s*\(\s*(?:true)?\s*\)",
    re.IGNORECASE,
)
_PHP_ASSERT_RE = re.compile(
    r"\$this->assert\w+\s*\(|\$this->expectException\w*\s*\("
    r"|\bexpect\s*\(|\bassert\w*\s*\(|\bshouldReceive\s*\(",
    re.IGNORECASE,
)


def _lint_php_source(
    source: str,
    rel_path: str,
    *,
    spec_id: str | None = None,
) -> list[TestLintFinding]:
    findings: list[TestLintFinding] = []
    lines = source.splitlines()

    matches: list[tuple[re.Match[str], str]] = []
    for m in _PHP_PHPUNIT_RE.finditer(source):
        matches.append((m, m.group("name")))
    for m in _PHP_PEST_RE.finditer(source):
        matches.append((m, m.group("name") or "<anonymous>"))
    matches.sort(key=lambda item: item[0].start())

    for m, name in matches:
        open_idx = m.end() - 1
        extracted = _extract_braced_block(source, open_idx)
        if extracted is None:
            continue
        raw_body, close_idx = extracted
        start_ln = _line_number_at(source, m.start())
        end_ln = _line_number_at(source, close_idx)
        if _has_opt_out(lines, start_ln, end_ln):
            continue

        code_body = _strip_c_comments(raw_body).strip()
        if not code_body:
            findings.append(
                TestLintFinding(
                    code="fake_green_empty_test",
                    message=f"PHP test '{name}' in '{rel_path}:{start_ln}' has an empty body.",
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )
            continue

        top_level = _strip_braced_subblocks(code_body)
        if _PHP_SKIP_RE.search(top_level):
            findings.append(
                TestLintFinding(
                    code="fake_green_unconditional_skip",
                    message=(
                        f"PHP test '{name}' in '{rel_path}:{start_ln}' calls "
                        "markTestSkipped() unconditionally (or add '// spechatch: allow-fake-green')."
                    ),
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

        for tm in _PHP_TRIVIAL_RE.finditer(code_body):
            t_ln = start_ln + code_body.count("\n", 0, tm.start())
            findings.append(
                TestLintFinding(
                    code="fake_green_trivial_assert",
                    message=(
                        f"PHP test '{name}' in '{rel_path}:{t_ln}' contains a trivial "
                        "constant-truth assertion (or add '// spechatch: allow-fake-green')."
                    ),
                    path=rel_path,
                    line=t_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

        if not _PHP_ASSERT_RE.search(code_body):
            findings.append(
                TestLintFinding(
                    code="fake_green_no_assertions",
                    message=(
                        f"PHP test '{name}' in '{rel_path}:{start_ln}' has no assertions "
                        "(add an assertion or '// spechatch: allow-no-assert')."
                    ),
                    path=rel_path,
                    line=start_ln,
                    spec_id=spec_id,
                    test_name=name,
                )
            )

    return findings


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _is_discoverable_test_file(path: Path) -> bool:
    name = path.name
    suffix = path.suffix.lower()
    if suffix in _PYTHON_EXTS:
        return name.startswith("test_") or name.endswith("_test.py")
    if suffix in _JS_TS_EXTS:
        return ".test." in name or ".spec." in name
    if name.endswith(_GO_SUFFIX):
        return True
    if suffix in _RUST_EXTS:
        return True
    if suffix in _PHP_EXTS:
        return name.endswith("Test.php") or name.endswith("test.php")
    return False


def lint_test_file(
    path: Path,
    rel_path: str,
    *,
    spec_id: str | None = None,
) -> list[TestLintFinding]:
    """Lint a single test file by extension. Unsupported extensions return []."""
    if not path.is_file():
        return []
    norm_rel = _normalize_rel(rel_path)
    suffix = path.suffix.lower()
    name = path.name

    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []

    if suffix in _PYTHON_EXTS:
        return _lint_python_source(source, norm_rel, spec_id=spec_id)
    if suffix in _JS_TS_EXTS:
        return _lint_js_ts_source(source, norm_rel, spec_id=spec_id)
    if name.endswith(_GO_SUFFIX):
        return _lint_go_source(source, norm_rel, spec_id=spec_id)
    if suffix in _RUST_EXTS:
        return _lint_rust_source(source, norm_rel, spec_id=spec_id)
    if suffix in _PHP_EXTS:
        return _lint_php_source(source, norm_rel, spec_id=spec_id)
    return []


def lint_linked_tests(
    config: ProjectConfig,
    specs: list[SpecRecord],
    cwd: Path,
    *,
    spec_id: str | None = None,
    only_files: set[str] | None = None,
) -> list[TestLintFinding]:
    """Lint all supported test files referenced by `tests.paths` across specs.

    When ``only_files`` is provided (e.g. from ``--staged`` or ``--diff <base>``),
    only candidate test files whose normalized POSIX path is in ``only_files`` are linted
    so untouched legacy test files never block unrelated team PRs.
    """
    del config  # Reserved for future per-project lint rule configuration
    normalized_filter = {_normalize_rel(p) for p in only_files} if only_files is not None else None
    findings: list[TestLintFinding] = []
    seen_files: set[str] = set()

    for spec in specs:
        if spec_id is not None and spec.id != spec_id:
            continue
        linked_targets = [p for paths in spec.linked_tests.values() for p in paths]
        for raw_target in linked_targets:
            clean = raw_target.split("::", 1)[0].strip()
            if not clean:
                continue
            target = (cwd / clean).resolve()
            if not target.exists():
                continue

            candidate_files: list[Path] = []
            if target.is_file():
                candidate_files.append(target)
            elif target.is_dir():
                for child in sorted(target.rglob("*")):
                    if child.is_file() and _is_discoverable_test_file(child):
                        candidate_files.append(child)

            for file_path in candidate_files:
                try:
                    rel = file_path.relative_to(cwd.resolve()).as_posix()
                except ValueError:
                    rel = _normalize_rel(str(file_path))
                if normalized_filter is not None and rel not in normalized_filter:
                    continue
                if rel in seen_files:
                    continue
                seen_files.add(rel)
                findings.extend(lint_test_file(file_path, rel, spec_id=spec.id))

    return findings
