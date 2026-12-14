"""Deterministic, zero-LLM brownfield surface discovery engine (`spechatch hatch`)."""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

import yaml
from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.roadmap import sync_roadmap
from spechatch.specs import create_spec, discover_specs
from spechatch.wizard import WizardPrompter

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


HatchItemStatus = Literal["created", "skipped_existing", "dry_run"]


class HatchedSpecResult(BaseModel):
    """Outcome for a single candidate processed by `hatch_candidates()`."""

    spec_id: str | None = None
    title: str
    path: str | None = None
    source_files: list[str] = Field(default_factory=list)
    linked_tests: list[str] = Field(default_factory=list)
    status: HatchItemStatus


class HatchRunReport(BaseModel):
    """Structured report returned by `hatch_candidates()`."""

    project: str
    dry_run: bool = False
    created_count: int = 0
    skipped_count: int = 0
    results: list[HatchedSpecResult] = Field(default_factory=list)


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


def _parse_frontmatter_dict(raw_text: str) -> dict[str, object]:
    if not raw_text.startswith("---\n"):
        return {}
    end_idx = raw_text.find("\n---\n", 4)
    if end_idx == -1:
        return {}
    try:
        loaded = yaml.safe_load(raw_text[4:end_idx])
    except yaml.YAMLError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _existing_hatched_sources(config: ProjectConfig, cwd: Path) -> set[str]:
    """Return set of normalized source file paths already recorded in `hatched_from:` frontmatter."""
    covered: set[str] = set()
    existing, _ = discover_specs(config, cwd)
    for rec in existing:
        text = _read_text_safe(rec.primary_file)
        if not text:
            continue
        fm = _parse_frontmatter_dict(text)
        hatched = fm.get("hatched_from")
        if isinstance(hatched, list):
            for item in hatched:
                if isinstance(item, str) and item.strip():
                    covered.add(item.strip())
    return covered


def _enrich_frontmatter(
    raw_primary_text: str,
    *,
    linked_tests: list[str],
    source_files: list[str],
) -> str:
    fm = _parse_frontmatter_dict(raw_primary_text)
    if linked_tests:
        tests_block = fm.get("tests")
        tests_dict: dict[str, object] = (
            dict(tests_block) if isinstance(tests_block, dict) else {"required": True}
        )
        tests_dict["paths"] = list(linked_tests)
        fm["tests"] = tests_dict
    fm["hatched_from"] = list(source_files)
    dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{dumped}\n---\n\n"


def _render_hatched_spec_body(spec_id: str, cand: ModuleCandidate) -> str:
    src_list = ", ".join(f"`{p}`" for p in cand.source_files)
    surface_lines: list[str] = [f"- **Language:** `{cand.language}`", f"- **Source:** {src_list}"]
    if cand.endpoints:
        ep_items = ", ".join(f"`{ep.method} {ep.path}`" for ep in cand.endpoints[:10])
        surface_lines.append(f"- **Endpoints ({len(cand.endpoints)}):** {ep_items}")
    if cand.commands:
        cmd_items = ", ".join(f"`{c.name}`" for c in cand.commands[:10])
        surface_lines.append(f"- **CLI Commands ({len(cand.commands)}):** {cmd_items}")
    if cand.models:
        model_items = ", ".join(f"`{m.name}` ({m.kind})" for m in cand.models[:10])
        surface_lines.append(f"- **Models / Classes ({len(cand.models)}):** {model_items}")
    if cand.public_symbols:
        sym_items = ", ".join(f"`{s}`" for s in cand.public_symbols[:10])
        surface_lines.append(f"- **Public Symbols ({len(cand.public_symbols)}):** {sym_items}")

    ac_lines: list[str] = []
    ac_num = 1
    for ep in cand.endpoints[:5]:
        ac_lines.append(
            f"- [ ] **AC-{ac_num}:** **GIVEN** a valid request to `{ep.method} {ep.path}`, "
            f"**WHEN** the `{cand.title}` handler executes, **THEN** it returns the expected "
            f"response contract. [NEEDS CLARIFICATION: Confirm exact status codes, auth rules, and payload schema for `{ep.method} {ep.path}`]"
        )
        ac_num += 1
    for cmd in cand.commands[:5]:
        ac_lines.append(
            f"- [ ] **AC-{ac_num}:** **GIVEN** valid arguments for `{cmd.name}`, "
            f"**WHEN** the command executes, **THEN** it completes cleanly with exit code `0`. "
            f"[NEEDS CLARIFICATION: Confirm flags, side effects, and error exit codes for `{cmd.name}`]"
        )
        ac_num += 1
    if not ac_lines:
        sym_label = f"`{cand.public_symbols[0]}`" if cand.public_symbols else f"`{cand.title}`"
        ac_lines.append(
            f"- [ ] **AC-1:** **GIVEN** valid inputs to {sym_label}, "
            f"**WHEN** invoked, **THEN** it produces the expected observable behavior. "
            f"[NEEDS CLARIFICATION: Define concrete observable outputs and invariants for `{cand.title}`]"
        )

    return "\n".join(
        [
            f"# {spec_id} — {cand.title}",
            "",
            "## 1. Intent & Problem",
            "",
            f"Brownfield baseline specification hatched from existing `{cand.language}` module {src_list}.",
            "",
            "[NEEDS CLARIFICATION: Summarize the business purpose and user-facing intent of this module.]",
            "",
            "## 2. Scope & Non-Goals",
            "",
            "### In Scope",
            *surface_lines,
            "",
            "### Out of Scope",
            "- [NEEDS CLARIFICATION: List explicit non-goals and excluded responsibilities.]",
            "",
            "## 3. Acceptance Criteria",
            "",
            *ac_lines,
            "",
            "## 4. Edge Cases, Empty States & Error Handling",
            "",
            "- Invalid / empty input: [NEEDS CLARIFICATION: Specify validation and error responses.]",
            "- Failure / auth boundaries: [NEEDS CLARIFICATION: Specify authorization, timeout, and failure behavior.]",
            "",
            "## 5. Clarifications / Open Questions",
            "",
            "- Run `spechatch clarify "
            + spec_id
            + "` to resolve the markers above before promoting this draft.",
            "",
        ]
    )


def _render_hatched_plan_body(spec_id: str, cand: ModuleCandidate) -> str:
    src_bullets = "\n".join(f"- `{p}` (`{cand.language}`)" for p in cand.source_files)
    contract_lines: list[str] = []
    for ep in cand.endpoints:
        handler_part = f" (`{ep.handler}`)" if ep.handler else ""
        contract_lines.append(f"- HTTP `{ep.method} {ep.path}`{handler_part}")
    for cmd in cand.commands:
        summary_part = f" — {cmd.summary}" if cmd.summary else ""
        contract_lines.append(f"- CLI `{cmd.name}`{summary_part}")
    for model in cand.models:
        contract_lines.append(f"- Model `{model.name}` (`{model.kind}`)")
    contracts_md = (
        "\n".join(contract_lines)
        if contract_lines
        else "- No explicit routes/CLI commands/models detected; review public symbols in source."
    )

    if cand.linked_tests:
        test_lines = "\n".join(f"- `{t}`" for t in cand.linked_tests)
    else:
        test_lines = "- [NEEDS CLARIFICATION: No matching test files were discovered; add automated test coverage.]"

    return "\n".join(
        [
            f"# {spec_id} — Technical Plan",
            "",
            "## 1. Architecture & Modules",
            "",
            src_bullets,
            "",
            "## 2. Data Contracts & Dependencies",
            "",
            contracts_md,
            "",
            "## 3. Test Strategy",
            "",
            test_lines,
            "",
        ]
    )


def select_candidates_interactively(
    candidates: list[ModuleCandidate],
    prompter: WizardPrompter,
) -> list[ModuleCandidate]:
    """Prompt the user to pick which discovered candidates to hatch into draft specs."""
    if not candidates:
        return []
    options: list[tuple[str, str]] = []
    by_key: dict[str, ModuleCandidate] = {}
    for idx, cand in enumerate(candidates, start=1):
        key = cand.source_files[0] if cand.source_files else f"{cand.slug}-{idx}"
        label = (
            f"[{cand.language}] {cand.title} ({key}) — "
            f"endpoints={len(cand.endpoints)}, commands={len(cand.commands)}, "
            f"models={len(cand.models)}, tests={len(cand.linked_tests)}"
        )
        options.append((key, label))
        by_key[key] = cand
    selected_keys = prompter.multi_select(
        "Select brownfield modules to hatch into draft specs",
        options,
        defaults=[k for k, _ in options],
    )
    return [by_key[k] for k in selected_keys if k in by_key]


def hatch_candidates(
    config: ProjectConfig,
    cwd: Path,
    candidates: list[ModuleCandidate],
    *,
    dry_run: bool = False,
    force: bool = False,
    epic_id: str | None = None,
    authors: list[str] | None = None,
    locale: str | None = None,
) -> HatchRunReport:
    """Scaffold `draft` specs on disk for the selected brownfield `candidates`."""
    resolved_cwd = cwd.resolve()
    already_hatched = set() if force else _existing_hatched_sources(config, resolved_cwd)
    results: list[HatchedSpecResult] = []
    created_count = 0
    skipped_count = 0

    for cand in candidates:
        primary_src = cand.source_files[0] if cand.source_files else ""
        if primary_src and primary_src in already_hatched:
            skipped_count += 1
            results.append(
                HatchedSpecResult(
                    spec_id=None,
                    title=cand.title,
                    path=None,
                    source_files=list(cand.source_files),
                    linked_tests=list(cand.linked_tests),
                    status="skipped_existing",
                )
            )
            continue

        if dry_run:
            results.append(
                HatchedSpecResult(
                    spec_id=None,
                    title=cand.title,
                    path=None,
                    source_files=list(cand.source_files),
                    linked_tests=list(cand.linked_tests),
                    status="dry_run",
                )
            )
            continue

        record = create_spec(
            config,
            resolved_cwd,
            kind="spec",
            title=cand.title,
            epic_id=epic_id,
            authors=authors,
            locale=locale,
        )
        raw_primary = record.primary_file.read_text(encoding="utf-8")
        fm_header = _enrich_frontmatter(
            raw_primary,
            linked_tests=cand.linked_tests,
            source_files=cand.source_files,
        )
        record.primary_file.write_text(
            fm_header + _render_hatched_spec_body(record.id, cand),
            encoding="utf-8",
            newline="\n",
        )
        plan_file = record.path / "plan.md" if record.path.is_dir() else None
        if plan_file is not None and plan_file.is_file():
            plan_file.write_text(
                _render_hatched_plan_body(record.id, cand),
                encoding="utf-8",
                newline="\n",
            )
        if primary_src:
            already_hatched.add(primary_src)
        created_count += 1
        rel_spec = record.path.relative_to(resolved_cwd).as_posix()
        results.append(
            HatchedSpecResult(
                spec_id=record.id,
                title=cand.title,
                path=rel_spec,
                source_files=list(cand.source_files),
                linked_tests=list(cand.linked_tests),
                status="created",
            )
        )

    if created_count > 0 and not dry_run:
        sync_roadmap(config, resolved_cwd, locale=locale)

    return HatchRunReport(
        project=config.project,
        dry_run=dry_run,
        created_count=created_count,
        skipped_count=skipped_count,
        results=results,
    )


def render_hatch_run_text(report: HatchRunReport) -> str:
    """Render human-readable summary of a `hatch_candidates()` run."""
    header = (
        f"SpecHatch Hatch Dry-Run — {report.project}"
        if report.dry_run
        else f"SpecHatch Hatch Summary — {report.project}"
    )
    lines = [
        header,
        f"Created: {report.created_count} | Skipped (already hatched): {report.skipped_count} | Total: {len(report.results)}",
    ]
    if not report.results:
        lines.append("")
        lines.append("No candidate modules selected.")
        return "\n".join(lines) + "\n"
    lines.append("")
    for item in report.results:
        src = ", ".join(item.source_files)
        if item.status == "created":
            lines.append(f"  [CREATED]  {item.spec_id} — {item.title} ({src}) -> {item.path}")
        elif item.status == "skipped_existing":
            lines.append(
                f"  [SKIPPED]  {item.title} ({src}) — already hatched (use --force to re-hatch)"
            )
        else:
            lines.append(f"  [DRY-RUN]  {item.title} ({src}) — would scaffold draft spec")
    if report.created_count > 0 and not report.dry_run:
        lines.append("")
        lines.append(
            "Updated specs/ROADMAP.md. Run `spechatch clarify <id>` to refine hatched drafts."
        )
    return "\n".join(lines) + "\n"
