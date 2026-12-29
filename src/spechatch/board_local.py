"""Local offline Spec Board data builder and loopback 127.0.0.1 preview server (E-0009 / 000122)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pydantic import ValidationError

from spechatch.board_reports import (
    BoardReportError,
    BoardReportRequest,
    generate_local_board_report,
)
from spechatch.config import ProjectConfig
from spechatch.decisions import collect_decisions
from spechatch.lessons import collect_lessons
from spechatch.repair_loop import load_run_ledger
from spechatch.specs import compute_upstream_invalidation, discover_specs
from spechatch.versioning import VersionError, detect_project_version

_STATIC_DIR = Path(__file__).resolve().parent / "incubator" / "static"
_CORE_BOARD_STATUSES: tuple[str, ...] = (
    "draft",
    "clarified",
    "approved",
    "in_progress",
    "in_review",
    "done",
)
_STATIC_ASSETS: dict[str, tuple[Path, str]] = {
    "board.js": (_STATIC_DIR / "board.js", "application/javascript; charset=utf-8"),
    "board.css": (_STATIC_DIR / "board.css", "text/css; charset=utf-8"),
    "spechatch-icon.svg": (_STATIC_DIR / "spechatch-icon.svg", "image/svg+xml"),
}

LOCAL_BOARD_CSP = (
    "default-src 'none'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'"
)


def compute_local_board_fingerprint(config: ProjectConfig, cwd: Path) -> str:
    """Compute a lightweight SHA-256 stat fingerprint across local spec & decision markdown files."""
    roots: list[Path] = []
    specs_root = (cwd / config.paths.specs_dir).resolve()
    roots.append(specs_root)
    decisions_root = (cwd / config.resolved_decisions_dir()).resolve()
    if decisions_root != specs_root and specs_root not in decisions_root.parents:
        roots.append(decisions_root)
    lessons_root = (cwd / config.resolved_lessons_dir()).resolve()
    if lessons_root not in roots and specs_root not in lessons_root.parents:
        roots.append(lessons_root)

    entries: list[str] = []
    for root in roots:
        if not root.is_dir():
            continue
        for md_path in root.rglob("*.md"):
            try:
                st = md_path.stat()
            except OSError:
                continue
            try:
                rel = md_path.resolve().relative_to(cwd.resolve()).as_posix()
            except ValueError:
                rel = md_path.as_posix()
            entries.append(f"{rel}:{st.st_mtime_ns}:{st.st_size}")

    entries.sort()
    digest = hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()
    return digest


def build_local_board_data(config: ProjectConfig, cwd: Path) -> dict[str, Any]:
    """Build a BoardDataResponse-compatible payload directly from local specs & decisions."""
    specs, _parse_errors = discover_specs(config, cwd)
    stale_map = compute_upstream_invalidation(specs, depth=config.verify.invalidation_depth)
    decisions = collect_decisions(specs, status="all", config=config, cwd=cwd)
    lessons, _lesson_errors = collect_lessons(config, cwd, status="all")
    now_iso = datetime.now(UTC).isoformat()

    known_ids = {s.id for s in specs}
    epic_points_by_id: dict[str, int] = {}
    for s in specs:
        if s.epic_id and s.estimate is not None:
            epic_points_by_id[s.epic_id] = epic_points_by_id.get(s.epic_id, 0) + s.estimate
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    observed_statuses: list[str] = []

    done_count = 0
    in_progress_count = 0

    for spec in specs:
        if spec.status not in observed_statuses:
            observed_statuses.append(spec.status)
        if spec.status == "done":
            done_count += 1
        elif spec.status == "in_progress":
            in_progress_count += 1

        links_payload = [
            {
                "provider": lk.provider,
                "kind": lk.kind,
                "ref": lk.ref,
                "url": lk.url,
                "title": lk.title,
                "relation": lk.relation,
            }
            for lk in spec.links
        ]

        node_stale = stale_map.get(spec.id, [])
        node_ledger = load_run_ledger(cwd, spec.id)
        nodes.append(
            {
                "id": spec.id,
                "kind": spec.kind,
                "title": spec.title,
                "status": spec.status,
                "epic_id": spec.epic_id,
                "estimate": spec.estimate,
                "epic_points_total": epic_points_by_id.get(spec.id)
                if spec.kind == "epic"
                else None,
                "version": spec.version,
                "owner": spec.authors[0] if spec.authors else None,
                "depends_on": list(spec.depends_on),
                "tasks_done": spec.tasks_done,
                "tasks_total": spec.tasks_total,
                "test_status": "none",
                "health": "untested",
                "needs_revalidation": bool(node_stale),
                "stale_upstream_ids": node_stale,
                "needs_human": bool(node_ledger.needs_human) if node_ledger is not None else False,
                "repair_verdict": node_ledger.verdict if node_ledger is not None else None,
                "closed_reason": spec.closed_reason,
                "lease": None,
                "links": links_payload,
                "updated_at": now_iso,
            }
        )

        if spec.epic_id and spec.epic_id in known_ids:
            edges.append(
                {"source": spec.epic_id, "target": spec.id, "kind": "epic", "stale": False}
            )
        for dep_id in spec.depends_on:
            if dep_id in known_ids:
                edges.append(
                    {
                        "source": dep_id,
                        "target": spec.id,
                        "kind": "depends_on",
                        "stale": dep_id in node_stale,
                    }
                )

    ordered_statuses = [
        st
        for st in config.statuses.definitions
        if st in observed_statuses or st in _CORE_BOARD_STATUSES
    ]
    for st in observed_statuses:
        if st not in ordered_statuses:
            ordered_statuses.append(st)

    dec_views = [
        {
            "id": d.id,
            "status": d.status,
            "choice": d.choice,
            "rejected": list(d.rejected),
            "reason": d.reason,
            "scope": list(d.scope),
            "specs": [d.spec_id] if d.spec_id else [],
            "version": d.version,
            "superseded_by": d.superseded_by,
        }
        for d in decisions
    ]

    try:
        current_version: str | None = detect_project_version(cwd).version
    except VersionError:
        current_version = None

    lesson_views = [
        {
            "id": item.id,
            "title": item.title,
            "status": item.status,
            "severity": item.severity,
            "source_spec": item.source_spec,
            "scope": list(item.scope),
            "tags": list(item.tags),
            "error_signature": item.error_signature,
            "promoted_to": item.promoted_to,
            "file_path": item.file_path,
        }
        for item in lessons
    ]

    return {
        "local_mode": True,
        "fingerprint": compute_local_board_fingerprint(config, cwd),
        "project": {
            "slug": config.project,
            "name": config.project,
            "current_version": current_version,
        },
        "statuses": ordered_statuses,
        "summary": {
            "total": len(nodes),
            "done": done_count,
            "in_progress": in_progress_count,
            "regressed": 0,
            "active_leases": 0,
        },
        "nodes": nodes,
        "edges": edges,
        "decisions": dec_views,
        "lessons": lesson_views,
    }


def create_local_board_server(
    config: ProjectConfig,
    cwd: Path,
    *,
    port: int = 0,
) -> ThreadingHTTPServer:
    """Create a loopback-only (127.0.0.1) HTTP server serving the static Spec Board locally."""
    slug = config.project

    class _LocalBoardHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def _send_security_headers(self, *, csp: bool = False) -> None:
            if csp:
                self.send_header("Content-Security-Policy", LOCAL_BOARD_CSP)
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Cross-Origin-Opener-Policy", "same-origin")
                self.send_header(
                    "Permissions-Policy",
                    "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
                )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Cache-Control", "no-store")

        def _write_bytes(
            self,
            status_code: int,
            body: bytes,
            content_type: str,
            *,
            csp: bool = False,
        ) -> None:
            self.send_response(status_code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self._send_security_headers(csp=csp)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", f"/ui/projects/{slug}/board"):
                html_path = _STATIC_DIR / "board.html"
                self._write_bytes(
                    HTTPStatus.OK,
                    html_path.read_bytes(),
                    "text/html; charset=utf-8",
                    csp=True,
                )
                return

            if path == f"/api/spechatch/v1/projects/{slug}/board/data":
                payload = json.dumps(build_local_board_data(config, cwd)).encode("utf-8")
                self._write_bytes(HTTPStatus.OK, payload, "application/json; charset=utf-8")
                return

            if path == f"/api/spechatch/v1/projects/{slug}/board/fingerprint":
                payload = json.dumps(
                    {"fingerprint": compute_local_board_fingerprint(config, cwd)}
                ).encode("utf-8")
                self._write_bytes(HTTPStatus.OK, payload, "application/json; charset=utf-8")
                return

            if path.startswith("/ui/static/"):
                asset = path[len("/ui/static/") :]
                entry = _STATIC_ASSETS.get(asset)
                if entry is not None:
                    asset_path, media_type = entry
                    if asset_path.is_file():
                        self._write_bytes(HTTPStatus.OK, asset_path.read_bytes(), media_type)
                        return

            self._write_bytes(HTTPStatus.NOT_FOUND, b"Not found", "text/plain; charset=utf-8")

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path != f"/api/spechatch/v1/projects/{slug}/board/reports":
                self._write_bytes(HTTPStatus.NOT_FOUND, b"Not found", "text/plain; charset=utf-8")
                return

            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                err = json.dumps({"detail": "Invalid Content-Length header."}).encode("utf-8")
                self._write_bytes(HTTPStatus.BAD_REQUEST, err, "application/json; charset=utf-8")
                return

            if content_length > 65536:
                # Drain bounded unread request bytes before sending 413 so Windows Winsock
                # does not emit a TCP RST (WinError 10053) when closing the connection.
                remaining = min(content_length, 262144)
                while remaining > 0:
                    chunk = self.rfile.read(min(remaining, 16384))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                err = json.dumps({"detail": "Request body exceeds 64 KiB limit."}).encode("utf-8")
                self._write_bytes(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE, err, "application/json; charset=utf-8"
                )
                return

            raw_body = self.rfile.read(max(content_length, 0))
            try:
                data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except (UnicodeDecodeError, ValueError):
                err = json.dumps({"detail": "Invalid JSON request body."}).encode("utf-8")
                self._write_bytes(HTTPStatus.BAD_REQUEST, err, "application/json; charset=utf-8")
                return

            if not isinstance(data, dict):
                err = json.dumps({"detail": "Request body must be a JSON object."}).encode("utf-8")
                self._write_bytes(
                    HTTPStatus.UNPROCESSABLE_ENTITY, err, "application/json; charset=utf-8"
                )
                return

            try:
                req = BoardReportRequest.model_validate(data)
                report_resp = generate_local_board_report(config, cwd, req)
            except ValidationError as exc:
                err = json.dumps({"detail": exc.errors()}).encode("utf-8")
                self._write_bytes(
                    HTTPStatus.UNPROCESSABLE_ENTITY, err, "application/json; charset=utf-8"
                )
                return
            except BoardReportError as exc:
                err = json.dumps({"detail": str(exc)}).encode("utf-8")
                self._write_bytes(
                    HTTPStatus.UNPROCESSABLE_ENTITY, err, "application/json; charset=utf-8"
                )
                return

            payload = report_resp.model_dump_json().encode("utf-8")
            self._write_bytes(HTTPStatus.OK, payload, "application/json; charset=utf-8")

    return ThreadingHTTPServer(("127.0.0.1", port), _LocalBoardHandler)
