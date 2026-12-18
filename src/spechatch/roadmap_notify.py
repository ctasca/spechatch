"""Pure-stdlib roadmap summary webhook payload builders and standalone CLI dispatcher."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from typing import Any, Literal

from spechatch.roadmap_summary import RoadmapSummaryReport, SummaryItem

ROADMAP_SUMMARIZED_EVENT = "roadmap.summarized"
MAX_WEBHOOK_HIGHLIGHTS = 10
VALID_DIRECT_WEBHOOK_FORMATS: frozenset[str] = frozenset({"json", "slack", "discord", "teams"})
SummaryLayoutMode = Literal["chronological", "grouped"]

_BLOCKED_METADATA_HOSTS: frozenset[str] = frozenset(
    {
        "169.254.169.254",
        "metadata.google.internal",
        "metadata.goog",
        "fd00:ec2::254",
    }
)


class RoadmapNotifyError(Exception):
    """Raised when direct roadmap summary webhook validation or delivery fails."""


def validate_direct_webhook_url(url: str) -> str:
    """Validate that a webhook URL uses http(s) and does not target metadata/link-local hosts."""
    cleaned = url.strip()
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise RoadmapNotifyError(
            f"Unsupported webhook URL scheme '{parsed.scheme or 'none'}'. Use http:// or https://."
        )
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise RoadmapNotifyError("Webhook URL must include a valid hostname.")
    if hostname in _BLOCKED_METADATA_HOSTS:
        raise RoadmapNotifyError(
            f"Webhook URL host '{hostname}' is blocked for security (metadata endpoint)."
        )
    try:
        ip_obj = ipaddress.ip_address(hostname)
        if ip_obj.is_link_local:
            raise RoadmapNotifyError(
                f"Webhook URL host '{hostname}' is blocked for security (link-local address)."
            )
    except ValueError:
        pass
    return cleaned


def sign_direct_webhook_payload(secret: str, body: bytes) -> str:
    """Compute `sha256=<hex>` HMAC-SHA256 signature for a webhook request body."""
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def build_summary_event_data(
    report: RoadmapSummaryReport,
    *,
    max_highlights: int = MAX_WEBHOOK_HIGHLIGHTS,
    sort_order: Literal["newest", "oldest"] = "newest",
    mode: SummaryLayoutMode = "chronological",
) -> dict[str, Any]:
    """Build a compact, bounded event `data` dict from a `RoadmapSummaryReport`."""
    reverse = sort_order == "newest"

    def _item_sort_key(item: SummaryItem) -> tuple[str, str]:
        return (item.updated or item.created or item.effective_date or "", item.id)

    if mode == "grouped":
        epics = sorted(
            (item for item in report.shipped if item.kind == "epic"),
            key=_item_sort_key,
            reverse=reverse,
        )
        non_epics = sorted(
            (item for item in report.shipped if item.kind != "epic"),
            key=_item_sort_key,
            reverse=reverse,
        )
        ordered = epics + non_epics
    else:
        ordered = sorted(report.shipped, key=_item_sort_key, reverse=reverse)

    cap = max(1, max_highlights)
    selected = ordered[:cap]
    overflow_count = max(0, len(ordered) - len(selected))

    highlights = [
        {
            "id": item.id,
            "kind": item.kind,
            "title": item.title,
            "version": item.version,
        }
        for item in selected
    ]

    return {
        "audience": report.audience,
        "mode": mode,
        "date_from": report.date_from,
        "date_to": report.date_to,
        "epic_filter": report.epic_filter,
        "status_filter": list(report.status_filter),
        "metrics": report.metrics.model_dump(mode="json"),
        "highlights": highlights,
        "overflow_count": overflow_count,
        "versions": list(report.metrics.versions),
    }


def _format_window_label(data: dict[str, Any]) -> str:
    date_from = data.get("date_from")
    date_to = data.get("date_to")
    if date_from and date_to:
        return f"{date_from} → {date_to}"
    if date_from:
        return f"since {date_from}"
    if date_to:
        return f"up to {date_to}"
    return "all time"


def _format_versions_label(versions: list[Any]) -> str:
    cleaned = [str(v) for v in versions if v]
    if not cleaned:
        return "none"
    if len(cleaned) == 1:
        return f"v{cleaned[0]}"
    return f"v{cleaned[0]} → v{cleaned[-1]} ({len(cleaned)} releases)"


def format_roadmap_summary_text(project: str, data: dict[str, Any]) -> str:
    """Format a concise, scannable roadmap summary for Slack, Discord, and fallback text."""
    audience = str(data.get("audience") or "stakeholders")
    window = _format_window_label(data)
    metrics = data.get("metrics") or {}
    shipped = int(metrics.get("shipped") or 0)
    total = int(metrics.get("total") or 0)
    epics = int(metrics.get("epics_shipped") or 0)
    features = int(metrics.get("features_shipped") or 0)
    fixes = int(metrics.get("fixes_shipped") or 0)
    tasks_done = int(metrics.get("tasks_done") or 0)
    tasks_total = int(metrics.get("tasks_total") or 0)
    open_count = int(metrics.get("open") or 0)
    in_progress = int(metrics.get("in_progress") or 0)
    versions = data.get("versions") or metrics.get("versions") or []

    lines: list[str] = [
        f"[spechatch:{project}] **Roadmap Summary** ({window} · {audience})",
        (
            f"Shipped: **{shipped}/{total}** "
            f"(Epics: {epics}, Features: {features}, Fixes: {fixes}) | "
            f"Tasks: {tasks_done}/{tasks_total} | Open: {open_count + in_progress}"
        ),
    ]
    if versions:
        lines.append(f"Versions: {_format_versions_label(list(versions))}")

    highlights = [h for h in (data.get("highlights") or []) if isinstance(h, dict)]
    overflow_count = int(data.get("overflow_count") or 0)
    mode = str(data.get("mode") or "chronological")

    def _fmt_bullet(item: dict[str, Any]) -> str:
        item_id = str(item.get("id") or "")
        title = str(item.get("title") or "")
        ver = item.get("version")
        ver_part = f" (v{ver})" if ver else ""
        if audience == "stakeholders":
            return f"• {title}{ver_part}"
        return f"• `{item_id}` {title}{ver_part}"

    if highlights:
        if mode == "grouped":
            epic_items = [h for h in highlights if h.get("kind") == "epic"]
            other_items = [h for h in highlights if h.get("kind") != "epic"]
            if epic_items:
                lines.append("Shipped Epics:")
                lines.extend(_fmt_bullet(item) for item in epic_items)
            if other_items:
                lines.append("Recent Highlights:")
                lines.extend(_fmt_bullet(item) for item in other_items)
        else:
            lines.append("Highlights:")
            lines.extend(_fmt_bullet(item) for item in highlights)
        if overflow_count > 0:
            lines.append(f"… +{overflow_count} more shipped item(s)")
    elif shipped == 0:
        lines.append("No shipped items in this period.")

    return "\n".join(lines)


def build_roadmap_summary_teams_blocks(
    project: str, data: dict[str, Any]
) -> list[dict[str, object]]:
    """Build Microsoft Teams Adaptive Card body blocks for a `roadmap.summarized` event."""
    audience = str(data.get("audience") or "stakeholders")
    window = _format_window_label(data)
    metrics = data.get("metrics") or {}
    shipped = int(metrics.get("shipped") or 0)
    total = int(metrics.get("total") or 0)
    epics = int(metrics.get("epics_shipped") or 0)
    features = int(metrics.get("features_shipped") or 0)
    fixes = int(metrics.get("fixes_shipped") or 0)
    tasks_done = int(metrics.get("tasks_done") or 0)
    tasks_total = int(metrics.get("tasks_total") or 0)
    open_count = int(metrics.get("open") or 0) + int(metrics.get("in_progress") or 0)
    versions = data.get("versions") or metrics.get("versions") or []

    facts: list[dict[str, str]] = [
        {"title": "Window", "value": window},
        {"title": "Audience", "value": audience},
        {"title": "Shipped", "value": f"{shipped} / {total}"},
        {"title": "Breakdown", "value": f"{epics} epics · {features} features · {fixes} fixes"},
        {"title": "Tasks", "value": f"{tasks_done} / {tasks_total}"},
        {"title": "Open", "value": str(open_count)},
    ]
    if versions:
        facts.append({"title": "Versions", "value": _format_versions_label(list(versions))})
    if data.get("epic_filter"):
        facts.append({"title": "Epic Filter", "value": str(data["epic_filter"])})

    blocks: list[dict[str, object]] = [
        {
            "type": "TextBlock",
            "text": f"[{project}] Roadmap Summary ({window})",
            "weight": "Bolder",
            "size": "Medium",
            "wrap": True,
        },
        {
            "type": "FactSet",
            "facts": facts,
        },
    ]

    highlights = [h for h in (data.get("highlights") or []) if isinstance(h, dict)]
    overflow_count = int(data.get("overflow_count") or 0)
    mode = str(data.get("mode") or "chronological")

    def _fmt_teams_bullet(item: dict[str, Any]) -> str:
        item_id = str(item.get("id") or "")
        title = str(item.get("title") or "")
        ver = item.get("version")
        ver_part = f" (v{ver})" if ver else ""
        if audience == "stakeholders":
            return f"- {title}{ver_part}"
        return f"- `{item_id}` {title}{ver_part}"

    if highlights:
        if mode == "grouped":
            epic_items = [h for h in highlights if h.get("kind") == "epic"]
            other_items = [h for h in highlights if h.get("kind") != "epic"]
            if epic_items:
                blocks.append(
                    {
                        "type": "TextBlock",
                        "text": "**Shipped Epics**\n"
                        + "\n".join(_fmt_teams_bullet(item) for item in epic_items),
                        "wrap": True,
                        "spacing": "Medium",
                    }
                )
            if other_items:
                other_lines = [_fmt_teams_bullet(item) for item in other_items]
                if overflow_count > 0:
                    other_lines.append(f"- *+{overflow_count} more shipped item(s)*")
                blocks.append(
                    {
                        "type": "TextBlock",
                        "text": "**Recent Highlights**\n" + "\n".join(other_lines),
                        "wrap": True,
                        "spacing": "Medium",
                    }
                )
            elif overflow_count > 0:
                blocks.append(
                    {
                        "type": "TextBlock",
                        "text": f"*+{overflow_count} more shipped item(s)*",
                        "isSubtle": True,
                        "wrap": True,
                    }
                )
        else:
            bullet_lines = [_fmt_teams_bullet(item) for item in highlights]
            if overflow_count > 0:
                bullet_lines.append(f"- *+{overflow_count} more shipped item(s)*")
            blocks.append(
                {
                    "type": "TextBlock",
                    "text": "**Highlights**\n" + "\n".join(bullet_lines),
                    "wrap": True,
                    "spacing": "Medium",
                }
            )
    elif shipped == 0:
        blocks.append(
            {
                "type": "TextBlock",
                "text": "No shipped items in this period.",
                "isSubtle": True,
                "wrap": True,
            }
        )

    return blocks


def format_direct_summary_payload(
    report: RoadmapSummaryReport,
    *,
    payload_format: str = "json",
    sort_order: Literal["newest", "oldest"] = "newest",
    mode: SummaryLayoutMode = "chronological",
) -> bytes:
    """Render a `RoadmapSummaryReport` for direct webhook delivery (`json|slack|discord|teams`)."""
    fmt = (payload_format or "json").strip().lower()
    if fmt not in VALID_DIRECT_WEBHOOK_FORMATS:
        allowed = ", ".join(sorted(VALID_DIRECT_WEBHOOK_FORMATS))
        raise RoadmapNotifyError(f"Unsupported webhook format '{payload_format}'. Use: {allowed}.")

    data = build_summary_event_data(report, sort_order=sort_order, mode=mode)
    summary_text = format_roadmap_summary_text(report.project, data)

    if fmt == "slack":
        return json.dumps({"text": summary_text}).encode("utf-8")
    if fmt == "discord":
        return json.dumps({"content": summary_text}).encode("utf-8")
    if fmt == "teams":
        blocks = build_roadmap_summary_teams_blocks(report.project, data)
        return json.dumps(
            {
                "type": "message",
                "text": summary_text,
                "attachments": [
                    {
                        "contentType": "application/vnd.microsoft.card.adaptive",
                        "contentUrl": None,
                        "content": {
                            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                            "type": "AdaptiveCard",
                            "version": "1.4",
                            "body": blocks,
                        },
                    }
                ],
            }
        ).encode("utf-8")

    envelope = {
        "event": ROADMAP_SUMMARIZED_EVENT,
        "project_slug": report.project,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": data,
    }
    return json.dumps(envelope).encode("utf-8")


def send_direct_summary_webhook(
    url: str,
    report: RoadmapSummaryReport,
    *,
    payload_format: str = "json",
    secret: str | None = None,
    timeout: float = 10.0,
    sort_order: Literal["newest", "oldest"] = "newest",
    mode: SummaryLayoutMode = "chronological",
) -> tuple[int, str]:
    """Validate URL, render payload, and POST directly to a standalone webhook endpoint."""
    safe_url = validate_direct_webhook_url(url)
    body = format_direct_summary_payload(
        report,
        payload_format=payload_format,
        sort_order=sort_order,
        mode=mode,
    )
    headers = {
        "Content-Type": "application/json",
        "X-SpecHatch-Event": ROADMAP_SUMMARIZED_EVENT,
    }
    if secret:
        headers["X-SpecHatch-Signature-256"] = sign_direct_webhook_payload(secret, body)

    req = urllib.request.Request(safe_url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            code = int(getattr(resp, "status", 200))
            if 200 <= code < 300:
                return code, f"Delivered roadmap summary ({payload_format}) -> HTTP {code}"
            raise RoadmapNotifyError(f"Webhook endpoint returned HTTP {code}.")
    except urllib.error.HTTPError as exc:
        raise RoadmapNotifyError(
            f"Webhook endpoint returned HTTP {exc.code}: {exc.reason}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RoadmapNotifyError(f"Failed to deliver webhook: {exc}") from exc
