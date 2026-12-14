"""Deterministic, zero-LLM brownfield surface discovery engine (`spechatch hatch`)."""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field

_SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "node_modules",
        "vendor",
        "target",
        "dist",
        "build",
        ".next",
        ".nuxt",
        ".spechatch",
        "specs",
        "coverage",
        "htmlcov",
    }
)

_MAX_FILE_BYTES = 1_048_576  # 1 MiB


class HatchDiscoveryError(Exception):
    """Raised when `spechatch hatch` receives invalid paths or filter arguments."""


class ExtractedEndpoint(BaseModel):
    """Single HTTP/API route discovered in a source file."""

    method: str
    path: str
    handler: str | None = None
    line: int | None = None


class ExtractedCommand(BaseModel):
    """Single CLI command or subcommand discovered in a source file."""

    name: str
    summary: str | None = None
    line: int | None = None


class ExtractedModel(BaseModel):
    """Single data model, schema, or domain class discovered in a source file."""

    name: str
    kind: str
    line: int | None = None


class ModuleCandidate(BaseModel):
    """Candidate brownfield module ready to be hatched into a starter draft spec."""

    slug: str
    title: str
    language: str
    source_files: list[str] = Field(default_factory=list)
    endpoints: list[ExtractedEndpoint] = Field(default_factory=list)
    commands: list[ExtractedCommand] = Field(default_factory=list)
    models: list[ExtractedModel] = Field(default_factory=list)
    public_symbols: list[str] = Field(default_factory=list)
    linked_tests: list[str] = Field(default_factory=list)
    score: int = 0


class HatchDiscoveryReport(BaseModel):
    """Deterministic read-only inventory produced by `discover_brownfield_surfaces()`."""

    project: str
    root: str
    scanned_files: int = 0
    languages: list[str] = Field(default_factory=list)
    candidates: list[ModuleCandidate] = Field(default_factory=list)


@dataclass
class _FileSurface:
    endpoints: list[ExtractedEndpoint] = field(default_factory=list)
    commands: list[ExtractedCommand] = field(default_factory=list)
    models: list[ExtractedModel] = field(default_factory=list)
    public_symbols: list[str] = field(default_factory=list)


class LanguageExtractor(Protocol):
    """Pluggable deterministic extractor contract for a programming language."""

    @property
    def language(self) -> str: ...

    @property
    def extensions(self) -> tuple[str, ...]: ...

    def is_test_file(self, path: Path) -> bool: ...

    def extract(self, path: Path, text: str) -> _FileSurface: ...


def _read_text_safe(path: Path) -> str | None:
    try:
        if path.stat().st_size > _MAX_FILE_BYTES:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:4096]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _is_in_test_dir(rel_path: Path) -> bool:
    parts = {p.lower() for p in rel_path.parts[:-1]}
    return bool(parts & {"test", "tests", "__tests__", "spec"})


# ---------------------------------------------------------------------------
# Python AST Extractor
# ---------------------------------------------------------------------------

_PY_HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete", "options", "head", "route"})


def _py_str_const(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _py_dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _py_dotted_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


class PythonASTExtractor:
    """Deterministic stdlib `ast` extractor for Python routes, CLI commands, and models."""

    language = "python"
    extensions = (".py",)

    def is_test_file(self, path: Path) -> bool:
        name = path.name.lower()
        return name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"

    def extract(self, path: Path, text: str) -> _FileSurface:
        surface = _FileSurface()
        try:
            tree = ast.parse(text, filename=str(path))
        except SyntaxError:
            return surface

        seen_commands: set[str] = set()

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    surface.public_symbols.append(node.name)
                self._inspect_func_decorators(node, surface, seen_commands)
            elif isinstance(node, ast.ClassDef):
                if not node.name.startswith("_"):
                    surface.public_symbols.append(node.name)
                base_names = {_py_dotted_name(b).split(".")[-1] for b in node.bases}
                dec_names = {
                    _py_dotted_name(d.func if isinstance(d, ast.Call) else d).split(".")[-1]
                    for d in node.decorator_list
                }
                if base_names & {"BaseModel", "SQLModel", "BaseSettings"}:
                    surface.models.append(
                        ExtractedModel(name=node.name, kind="pydantic", line=node.lineno)
                    )
                elif "dataclass" in dec_names:
                    surface.models.append(
                        ExtractedModel(name=node.name, kind="dataclass", line=node.lineno)
                    )
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        self._inspect_func_decorators(item, surface, seen_commands)

        # Also inspect argparse `add_parser("...")` calls anywhere in the module
        for walk_node in ast.walk(tree):
            if isinstance(walk_node, ast.Call) and isinstance(walk_node.func, ast.Attribute):
                if walk_node.func.attr == "add_parser" and walk_node.args:
                    cmd_name = _py_str_const(walk_node.args[0])
                    if cmd_name and cmd_name not in seen_commands:
                        seen_commands.add(cmd_name)
                        help_str: str | None = None
                        for kw in walk_node.keywords:
                            if kw.arg == "help":
                                help_str = _py_str_const(kw.value)
                        surface.commands.append(
                            ExtractedCommand(name=cmd_name, summary=help_str, line=walk_node.lineno)
                        )

        return surface

    @staticmethod
    def _inspect_func_decorators(
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        surface: _FileSurface,
        seen_commands: set[str],
    ) -> None:
        doc_first = (ast.get_docstring(node) or "").splitlines()
        summary = doc_first[0].strip() if doc_first else None
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            func_name = _py_dotted_name(dec.func)
            attr = func_name.split(".")[-1].lower()
            if attr in _PY_HTTP_METHODS and dec.args:
                route_path = _py_str_const(dec.args[0])
                if route_path is not None and (route_path.startswith("/") or attr == "route"):
                    methods = [attr.upper()] if attr != "route" else ["ANY"]
                    for kw in dec.keywords:
                        if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            parsed = [
                                s.upper()
                                for elt in kw.value.elts
                                if (s := _py_str_const(elt)) is not None
                            ]
                            if parsed:
                                methods = parsed
                    for m in methods:
                        surface.endpoints.append(
                            ExtractedEndpoint(
                                method=m,
                                path=route_path,
                                handler=node.name,
                                line=node.lineno,
                            )
                        )
            elif attr == "command":
                explicit = _py_str_const(dec.args[0]) if dec.args else None
                for kw in dec.keywords:
                    if kw.arg == "name":
                        explicit = _py_str_const(kw.value) or explicit
                cmd_name = explicit or node.name.replace("_", "-")
                if cmd_name not in seen_commands:
                    seen_commands.add(cmd_name)
                    surface.commands.append(
                        ExtractedCommand(name=cmd_name, summary=summary, line=node.lineno)
                    )


# ---------------------------------------------------------------------------
# TypeScript / JavaScript Extractor
# ---------------------------------------------------------------------------

_TS_ROUTE_RE = re.compile(
    r"\b(?:app|router|server|fastify)\.(get|post|put|patch|delete|options|head)\s*\(\s*['\"`]([^'\"`]+)['\"`]",
    re.IGNORECASE,
)
_TS_NEXT_HANDLER_RE = re.compile(
    r"^\s*export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\b"
)
_TS_EXPORT_FUNC_RE = re.compile(
    r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|const)\s+([A-Za-z_][A-Za-z0-9_]*)\b"
)
_TS_MODEL_RE = re.compile(r"^\s*export\s+(?:interface|type|class)\s+([A-Z][A-Za-z0-9_]*)\b")


class TypeScriptJSExtractor:
    """Deterministic regex extractor for TypeScript and JavaScript modules."""

    language = "typescript"
    extensions = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")

    def is_test_file(self, path: Path) -> bool:
        name = path.name.lower()
        return ".test." in name or ".spec." in name

    def extract(self, path: Path, text: str) -> _FileSurface:
        surface = _FileSurface()
        is_next_route = path.stem.lower() == "route"
        for lineno, line in enumerate(text.splitlines(), start=1):
            for m in _TS_ROUTE_RE.finditer(line):
                surface.endpoints.append(
                    ExtractedEndpoint(
                        method=m.group(1).upper(),
                        path=m.group(2),
                        line=lineno,
                    )
                )
            if is_next_route:
                m_next = _TS_NEXT_HANDLER_RE.match(line)
                if m_next:
                    surface.endpoints.append(
                        ExtractedEndpoint(
                            method=m_next.group(1).upper(),
                            path=f"/{path.parent.name}",
                            handler=m_next.group(1),
                            line=lineno,
                        )
                    )
            m_model = _TS_MODEL_RE.match(line)
            if m_model:
                surface.models.append(
                    ExtractedModel(name=m_model.group(1), kind="type", line=lineno)
                )
                surface.public_symbols.append(m_model.group(1))
                continue
            m_fn = _TS_EXPORT_FUNC_RE.match(line)
            if m_fn:
                surface.public_symbols.append(m_fn.group(1))
        return surface


# ---------------------------------------------------------------------------
# Go Extractor
# ---------------------------------------------------------------------------

_GO_HTTP_HANDLE_RE = re.compile(r"\bHandleFunc\s*\(\s*\"([^\"]+)\"\s*,\s*([A-Za-z0-9_.]+)")
_GO_FRAMEWORK_ROUTE_RE = re.compile(
    r"\.(GET|POST|PUT|PATCH|DELETE|Get|Post|Put|Patch|Delete)\s*\(\s*\"([^\"]+)\""
)
_GO_EXPORTED_FUNC_RE = re.compile(r"^func\s+(?:\([^)]*\)\s+)?([A-Z][A-Za-z0-9_]*)\s*\(")
_GO_STRUCT_RE = re.compile(r"^type\s+([A-Z][A-Za-z0-9_]*)\s+struct\b")


class GoExtractor:
    """Deterministic regex extractor for Go routes, structs, and exported functions."""

    language = "go"
    extensions = (".go",)

    def is_test_file(self, path: Path) -> bool:
        return path.name.lower().endswith("_test.go")

    def extract(self, path: Path, text: str) -> _FileSurface:
        surface = _FileSurface()
        for lineno, line in enumerate(text.splitlines(), start=1):
            for m in _GO_HTTP_HANDLE_RE.finditer(line):
                surface.endpoints.append(
                    ExtractedEndpoint(
                        method="ANY",
                        path=m.group(1),
                        handler=m.group(2),
                        line=lineno,
                    )
                )
            for m in _GO_FRAMEWORK_ROUTE_RE.finditer(line):
                surface.endpoints.append(
                    ExtractedEndpoint(
                        method=m.group(1).upper(),
                        path=m.group(2),
                        line=lineno,
                    )
                )
            m_struct = _GO_STRUCT_RE.match(line)
            if m_struct:
                surface.models.append(
                    ExtractedModel(name=m_struct.group(1), kind="struct", line=lineno)
                )
                surface.public_symbols.append(m_struct.group(1))
                continue
            m_fn = _GO_EXPORTED_FUNC_RE.match(line)
            if m_fn:
                surface.public_symbols.append(m_fn.group(1))
        return surface


# ---------------------------------------------------------------------------
# Rust Extractor
# ---------------------------------------------------------------------------

_RUST_ATTR_ROUTE_RE = re.compile(
    r"#\[\s*(get|post|put|patch|delete)\s*\(\s*\"([^\"]+)\"",
    re.IGNORECASE,
)
_RUST_AXUM_ROUTE_RE = re.compile(
    r"\.route\s*\(\s*\"([^\"]+)\"\s*,\s*(?:routing::)?(get|post|put|patch|delete)\s*\("
)
_RUST_PUB_FN_RE = re.compile(r"^\s*pub\s+(?:async\s+)?fn\s+([a-zA-Z_][a-zA-Z0-9_]*)\b")
_RUST_PUB_STRUCT_RE = re.compile(r"^\s*pub\s+(?:struct|enum)\s+([A-Z][A-Za-z0-9_]*)\b")


class RustExtractor:
    """Deterministic regex extractor for Rust Actix/Rocket/Axum routes and public items."""

    language = "rust"
    extensions = (".rs",)

    def is_test_file(self, path: Path) -> bool:
        name = path.name.lower()
        return name.endswith("_test.rs") or name.startswith("test_")

    def extract(self, path: Path, text: str) -> _FileSurface:
        surface = _FileSurface()
        for lineno, line in enumerate(text.splitlines(), start=1):
            for m in _RUST_ATTR_ROUTE_RE.finditer(line):
                surface.endpoints.append(
                    ExtractedEndpoint(
                        method=m.group(1).upper(),
                        path=m.group(2),
                        line=lineno,
                    )
                )
            for m in _RUST_AXUM_ROUTE_RE.finditer(line):
                surface.endpoints.append(
                    ExtractedEndpoint(
                        method=m.group(2).upper(),
                        path=m.group(1),
                        line=lineno,
                    )
                )
            m_struct = _RUST_PUB_STRUCT_RE.match(line)
            if m_struct:
                surface.models.append(
                    ExtractedModel(name=m_struct.group(1), kind="struct", line=lineno)
                )
                surface.public_symbols.append(m_struct.group(1))
                continue
            m_fn = _RUST_PUB_FN_RE.match(line)
            if m_fn:
                surface.public_symbols.append(m_fn.group(1))
        return surface


# ---------------------------------------------------------------------------
# PHP Extractor (Laravel, Symfony, Artisan/Console, PHPUnit/Pest)
# ---------------------------------------------------------------------------

_PHP_LARAVEL_ROUTE_RE = re.compile(
    r"Route::(get|post|put|patch|delete|options|any|apiResource|resource)\s*\(\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)
_PHP_SYMFONY_ROUTE_RE = re.compile(
    r"#\[Route\(\s*['\"]([^'\"]+)['\"](?:[^\]]*methods\s*:\s*\[([^\]]+)\])?",
    re.IGNORECASE,
)
_PHP_ARTISAN_SIG_RE = re.compile(r"\$signature\s*=\s*['\"]([^\s'\"{}]+)")
_PHP_SYMFONY_CMD_RE = re.compile(r"#\[AsCommand\(\s*(?:name\s*:\s*)?['\"]([^'\"]+)['\"]")
_PHP_CLASS_RE = re.compile(
    r"^\s*(?:final\s+|readonly\s+|abstract\s+)?class\s+([A-Z][A-Za-z0-9_]*)\b"
)
_PHP_PUBLIC_FN_RE = re.compile(
    r"^\s*public\s+(?:static\s+)?function\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\("
)


class PhpExtractor:
    """Deterministic regex extractor for PHP (Laravel, Symfony, Artisan/Console)."""

    language = "php"
    extensions = (".php",)

    def is_test_file(self, path: Path) -> bool:
        return path.name.endswith("Test.php") or path.name.lower().endswith("_test.php")

    def extract(self, path: Path, text: str) -> _FileSurface:
        surface = _FileSurface()
        seen_commands: set[str] = set()
        for lineno, line in enumerate(text.splitlines(), start=1):
            for m in _PHP_LARAVEL_ROUTE_RE.finditer(line):
                verb = m.group(1).lower()
                method = "RESOURCE" if verb in {"resource", "apiresource"} else verb.upper()
                surface.endpoints.append(
                    ExtractedEndpoint(method=method, path=m.group(2), line=lineno)
                )
            for m in _PHP_SYMFONY_ROUTE_RE.finditer(line):
                raw_methods = m.group(2)
                if raw_methods:
                    methods = [
                        part.strip().strip("'\"").upper()
                        for part in raw_methods.split(",")
                        if part.strip().strip("'\"")
                    ]
                else:
                    methods = ["ANY"]
                for meth in methods:
                    surface.endpoints.append(
                        ExtractedEndpoint(method=meth, path=m.group(1), line=lineno)
                    )
            m_sig = _PHP_ARTISAN_SIG_RE.search(line)
            if m_sig and m_sig.group(1) not in seen_commands:
                seen_commands.add(m_sig.group(1))
                surface.commands.append(
                    ExtractedCommand(name=m_sig.group(1), summary="Artisan command", line=lineno)
                )
            m_sym_cmd = _PHP_SYMFONY_CMD_RE.search(line)
            if m_sym_cmd and m_sym_cmd.group(1) not in seen_commands:
                seen_commands.add(m_sym_cmd.group(1))
                surface.commands.append(
                    ExtractedCommand(
                        name=m_sym_cmd.group(1), summary="Symfony Console command", line=lineno
                    )
                )
            m_cls = _PHP_CLASS_RE.match(line)
            if m_cls:
                cls_name = m_cls.group(1)
                kind = "controller" if cls_name.endswith("Controller") else "class"
                surface.models.append(ExtractedModel(name=cls_name, kind=kind, line=lineno))
                surface.public_symbols.append(cls_name)
                continue
            m_fn = _PHP_PUBLIC_FN_RE.match(line)
            if m_fn and not m_fn.group(1).startswith("__"):
                surface.public_symbols.append(m_fn.group(1))
        return surface


DEFAULT_EXTRACTORS: tuple[LanguageExtractor, ...] = (
    PythonASTExtractor(),
    TypeScriptJSExtractor(),
    GoExtractor(),
    RustExtractor(),
    PhpExtractor(),
)

SUPPORTED_HATCH_LANGUAGES: tuple[str, ...] = tuple(ext.language for ext in DEFAULT_EXTRACTORS)


def _extractor_by_extension() -> dict[str, LanguageExtractor]:
    mapping: dict[str, LanguageExtractor] = {}
    for extractor in DEFAULT_EXTRACTORS:
        for ext in extractor.extensions:
            mapping[ext.lower()] = extractor
    return mapping


def _slugify(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", raw.strip().lower()).strip("-")
    return cleaned or "module"


def _human_title(stem: str) -> str:
    words = re.split(r"[-_]+", stem)
    return " ".join(w.capitalize() for w in words if w) or stem


def _normalize_test_stem(path: Path) -> str:
    name = path.name
    for suffix in (
        ".test.ts",
        ".test.tsx",
        ".test.js",
        ".test.jsx",
        ".spec.ts",
        ".spec.tsx",
        ".spec.js",
        ".spec.jsx",
        "_test.go",
        "_test.rs",
        "_test.py",
        "Test.php",
        "_test.php",
    ):
        if name.endswith(suffix):
            return name[: -len(suffix)].lower()
    stem = path.stem.lower()
    if stem.startswith("test_"):
        return stem[5:]
    return stem


def _index_test_files(
    cwd: Path,
    ext_map: dict[str, LanguageExtractor],
) -> tuple[dict[str, list[str]], dict[str, set[str]]]:
    """Return `(stem -> [rel_test_paths], rel_test_path -> imported_tokens)`."""
    by_stem: dict[str, list[str]] = {}
    py_imports: dict[str, set[str]] = {}

    for root, dirs, filenames in os.walk(cwd):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
        root_path = Path(root)
        for fname in sorted(filenames):
            fpath = root_path / fname
            ext = fpath.suffix.lower()
            extractor = ext_map.get(ext)
            if extractor is None:
                continue
            rel = fpath.relative_to(cwd)
            if not (extractor.is_test_file(fpath) or _is_in_test_dir(rel)):
                continue
            rel_posix = rel.as_posix()
            stem_key = _normalize_test_stem(fpath)
            by_stem.setdefault(stem_key, []).append(rel_posix)
            if ext == ".py":
                text = _read_text_safe(fpath)
                if text:
                    tokens: set[str] = set()
                    try:
                        tree = ast.parse(text, filename=rel_posix)
                    except SyntaxError:
                        tree = None
                    if tree is not None:
                        for node in ast.walk(tree):
                            if isinstance(node, ast.ImportFrom) and node.module:
                                for part in node.module.split("."):
                                    tokens.add(part.lower())
                            elif isinstance(node, ast.Import):
                                for alias in node.names:
                                    for part in alias.name.split("."):
                                        tokens.add(part.lower())
                    py_imports[rel_posix] = tokens
    return by_stem, py_imports


def _match_tests_for_source(
    rel_source: Path,
    language: str,
    tests_by_stem: dict[str, list[str]],
    py_test_imports: dict[str, set[str]],
) -> list[str]:
    stem_lower = rel_source.stem.lower()
    matched: set[str] = set()

    for candidate in tests_by_stem.get(stem_lower, []):
        matched.add(candidate)

    # For PHP controllers like PaymentController.php, also match PaymentTest.php
    if language == "php" and stem_lower.endswith("controller"):
        short = stem_lower[: -len("controller")]
        for candidate in tests_by_stem.get(short, []):
            matched.add(candidate)

    # For Next.js route.ts under api/payments/route.ts, match parent directory name
    if language == "typescript" and stem_lower == "route" and rel_source.parent.name:
        parent_key = rel_source.parent.name.lower()
        for candidate in tests_by_stem.get(parent_key, []):
            matched.add(candidate)

    # For Python modules, also match test files that explicitly import this module stem
    if language == "python" and stem_lower not in {
        "__init__",
        "main",
        "utils",
        "helpers",
        "models",
    }:
        for test_rel, imported in py_test_imports.items():
            if stem_lower in imported:
                matched.add(test_rel)

    return sorted(matched)


def _score_candidate(surface: _FileSurface, linked_tests: list[str]) -> int:
    return (
        len(surface.endpoints) * 5
        + len(surface.commands) * 5
        + len(surface.models) * 3
        + len(linked_tests) * 3
        + min(len(surface.public_symbols), 10)
    )


def _iter_source_files(
    cwd: Path,
    target_paths: list[str] | None,
    ext_map: dict[str, LanguageExtractor],
    lang_filter: str | None,
) -> list[tuple[Path, LanguageExtractor]]:
    roots: list[Path] = []
    if target_paths:
        for raw in target_paths:
            candidate = (
                (cwd / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
            )
            if not candidate.exists():
                raise HatchDiscoveryError(f"Target path does not exist: '{raw}'")
            try:
                candidate.relative_to(cwd)
            except ValueError as exc:
                raise HatchDiscoveryError(
                    f"Target path '{raw}' must be inside workspace '{cwd}'."
                ) from exc
            roots.append(candidate)
    else:
        roots.append(cwd)

    discovered: list[tuple[Path, LanguageExtractor]] = []
    seen: set[Path] = set()

    def _consider(fpath: Path) -> None:
        if fpath in seen or not fpath.is_file():
            return
        ext = fpath.suffix.lower()
        extractor = ext_map.get(ext)
        if extractor is None:
            return
        if lang_filter and extractor.language != lang_filter:
            return
        rel = fpath.relative_to(cwd)
        if extractor.is_test_file(fpath) or _is_in_test_dir(rel):
            return
        seen.add(fpath)
        discovered.append((fpath, extractor))

    for root in roots:
        if root.is_file():
            _consider(root)
            continue
        for cur_root, dirs, filenames in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
            cur_path = Path(cur_root)
            for fname in sorted(filenames):
                _consider(cur_path / fname)

    return discovered


def discover_brownfield_surfaces(
    cwd: Path,
    *,
    paths: list[str] | None = None,
    limit: int | None = None,
    lang_filter: str | None = None,
    project_name: str | None = None,
) -> HatchDiscoveryReport:
    """Deterministically inspect `cwd` (or `paths`) and return ranked starter-spec candidates."""
    resolved_cwd = cwd.resolve()
    normalized_lang = lang_filter.strip().lower() if lang_filter else None
    if normalized_lang == "js":
        normalized_lang = "typescript"
    if normalized_lang and normalized_lang not in SUPPORTED_HATCH_LANGUAGES:
        supported = ", ".join(SUPPORTED_HATCH_LANGUAGES)
        raise HatchDiscoveryError(
            f"Unsupported language filter '{lang_filter}'. Supported: {supported}."
        )
    if limit is not None and limit < 1:
        raise HatchDiscoveryError("--limit must be a positive integer (>= 1).")

    ext_map = _extractor_by_extension()
    tests_by_stem, py_test_imports = _index_test_files(resolved_cwd, ext_map)
    source_entries = _iter_source_files(resolved_cwd, paths, ext_map, normalized_lang)

    candidates: list[ModuleCandidate] = []
    languages_found: set[str] = set()

    for fpath, extractor in source_entries:
        text = _read_text_safe(fpath)
        if text is None:
            continue
        surface = extractor.extract(fpath, text)
        if not (surface.endpoints or surface.commands or surface.models or surface.public_symbols):
            continue

        rel = fpath.relative_to(resolved_cwd)
        rel_posix = rel.as_posix()
        linked_tests = _match_tests_for_source(
            rel,
            extractor.language,
            tests_by_stem,
            py_test_imports,
        )
        score = _score_candidate(surface, linked_tests)
        languages_found.add(extractor.language)

        stem_for_name = (
            rel.parent.name
            if rel.stem.lower() in {"route", "index", "mod", "__init__"} and rel.parent.name
            else rel.stem
        )
        candidates.append(
            ModuleCandidate(
                slug=_slugify(stem_for_name),
                title=_human_title(stem_for_name),
                language=extractor.language,
                source_files=[rel_posix],
                endpoints=surface.endpoints,
                commands=surface.commands,
                models=surface.models,
                public_symbols=surface.public_symbols,
                linked_tests=linked_tests,
                score=score,
            )
        )

    # Deterministic ranking: highest score first, then alphabetical source file path
    candidates.sort(key=lambda c: (-c.score, c.source_files[0] if c.source_files else c.slug))
    if limit is not None:
        candidates = candidates[:limit]

    return HatchDiscoveryReport(
        project=project_name or resolved_cwd.name,
        root=resolved_cwd.as_posix(),
        scanned_files=len(source_entries),
        languages=sorted(languages_found),
        candidates=candidates,
    )


def render_hatch_discovery_text(report: HatchDiscoveryReport) -> str:
    """Render a clean human-readable preview of discovered brownfield candidates."""
    lines: list[str] = [
        f"SpecHatch Brownfield Discovery — {report.project}",
        f"Scanned: {report.scanned_files} source file(s) | "
        f"Languages: {', '.join(report.languages) or 'none'} | "
        f"Candidates: {len(report.candidates)}",
    ]
    if not report.candidates:
        lines.append("")
        lines.append("No candidate modules discovered in the selected scope.")
        return "\n".join(lines) + "\n"

    lines.append("")
    for idx, cand in enumerate(report.candidates, start=1):
        src = ", ".join(cand.source_files)
        lines.append(f"  {idx:>2}. [{cand.language}] {cand.title} ({src}) — score={cand.score}")
        details: list[str] = []
        if cand.endpoints:
            details.append(f"endpoints={len(cand.endpoints)}")
        if cand.commands:
            details.append(f"commands={len(cand.commands)}")
        if cand.models:
            details.append(f"models={len(cand.models)}")
        if cand.public_symbols:
            details.append(f"symbols={len(cand.public_symbols)}")
        details.append(f"tests={len(cand.linked_tests)}")
        lines.append(f"      {', '.join(details)}")
        if cand.linked_tests:
            preview_tests = ", ".join(cand.linked_tests[:5])
            extra = f" (+{len(cand.linked_tests) - 5} more)" if len(cand.linked_tests) > 5 else ""
            lines.append(f"      linked tests: {preview_tests}{extra}")
    lines.append("")
    lines.append("Preview only (--dry-run): no spec files were written.")
    return "\n".join(lines) + "\n"
