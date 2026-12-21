"""Filtered actionable webhook dispatcher with payload presets, retries, delivery logs, and HMAC-SHA256 signing."""

from __future__ import annotations

import fnmatch
import hashlib
import hmac
import ipaddress
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime

from fastapi import BackgroundTasks
from sqlmodel import Session, col, select

from spechatch.incubator.crypto import new_id
from spechatch.incubator.database import get_db_engine
from spechatch.incubator.models import IncubatorEvent, ProjectWebhook, WebhookDelivery
from spechatch.roadmap_notify import (
    ROADMAP_SUMMARIZED_EVENT,
    build_roadmap_summary_teams_blocks,
    format_roadmap_summary_text,
)


def _parse_events(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except json.JSONDecodeError:
        pass
    return []


VALID_WEBHOOK_FORMATS: frozenset[str] = frozenset({"json", "slack", "discord", "teams"})
MAX_DELIVERIES_PER_WEBHOOK: int = 50
MAX_DIGEST_SPEC_IDS_DISPLAY: int = 15
_BATCHABLE_TEST_EVENTS: frozenset[str] = frozenset({"spec.regressed", "spec.recovered"})
_BLOCKED_METADATA_HOSTS: frozenset[str] = frozenset(
    {
        "169.254.169.254",
        "metadata.google.internal",
        "metadata.goog",
        "fd00:ec2::254",
    }
)


class WebhookValidationError(ValueError):
    """Raised when a webhook URL or payload format is invalid or disallowed."""


def validate_webhook_url(url: str) -> str:
    """Validate that a webhook URL uses http(s) and does not target cloud metadata endpoints."""
    cleaned = url.strip()
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise WebhookValidationError(
            f"Unsupported webhook URL scheme '{parsed.scheme or 'none'}'. Use http:// or https://."
        )
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise WebhookValidationError("Webhook URL must include a valid hostname.")
    if hostname in _BLOCKED_METADATA_HOSTS:
        raise WebhookValidationError(
            f"Webhook URL host '{hostname}' is blocked for security (metadata endpoint)."
        )
    try:
        ip_obj = ipaddress.ip_address(hostname)
        if ip_obj.is_link_local:
            raise WebhookValidationError(
                f"Webhook URL host '{hostname}' is blocked for security (link-local address)."
            )
    except ValueError:
        pass
    return cleaned


def sign_webhook_payload(secret: str, body: bytes) -> str:
    """Compute `sha256=<hex>` HMAC signature for a webhook request body."""
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def validate_webhook_template(template: str) -> str:
    """Validate a custom webhook payload template (ensuring JSON templates are valid JSON)."""
    cleaned = template.strip()
    if not cleaned:
        raise WebhookValidationError("Webhook payload template cannot be empty.")
    if cleaned.startswith(("{", "[")):
        sample = _substitute_tokens(cleaned, _SAMPLE_TEMPLATE_CTX, json_escape=True)
        try:
            json.loads(sample)
        except json.JSONDecodeError as exc:
            raise WebhookValidationError(f"Invalid JSON webhook template: {exc}") from exc
    return cleaned


_SAMPLE_TEMPLATE_CTX: dict[str, str] = {
    "event": "webhook.ping",
    "project": "demo",
    "spec_id": "000001",
    "title": "Sample Spec",
    "kind": "spec",
    "status": "done",
    "previous_status": "in_progress",
    "status_transition": "in_progress -> done",
    "version": "0.1.0",
    "actor": "tester",
    "next_action": "Review",
    "timestamp": "2026-01-01T00:00:00Z",
}


def _format_spec_ids_preview(
    spec_ids: list[str],
    limit: int = MAX_DIGEST_SPEC_IDS_DISPLAY,
) -> str:
    if len(spec_ids) <= limit:
        return ", ".join(spec_ids)
    shown = ", ".join(spec_ids[:limit])
    return f"{shown} (+{len(spec_ids) - limit} more)"


def batch_webhook_events(
    events: list[IncubatorEvent],
    *,
    threshold: int = 3,
) -> list[IncubatorEvent]:
    """Collapse bursts of > `threshold` test regression/recovery events into one digest per type.

    Setting `threshold <= 0` disables batching and returns all events individually.
    """
    if threshold <= 0 or not events:
        return list(events)

    grouped: dict[str, list[IncubatorEvent]] = {name: [] for name in _BATCHABLE_TEST_EVENTS}
    for ev in events:
        if ev.event in grouped:
            grouped[ev.event].append(ev)

    batched_by_event: dict[str, IncubatorEvent] = {}
    for event_name, group in grouped.items():
        if len(group) <= threshold:
            continue
        first = group[0]
        last = group[-1]
        spec_ids = [ev.spec_id for ev in group if ev.spec_id]
        commit_sha = next(
            (
                (ev.data or {}).get("commit_sha")
                for ev in group
                if (ev.data or {}).get("commit_sha")
            ),
            None,
        )
        branch = next(
            ((ev.data or {}).get("branch") for ev in group if (ev.data or {}).get("branch")),
            None,
        )
        digest_data: dict[str, object] = {
            "batched": True,
            "count": len(group),
            "spec_ids": spec_ids,
            "commit_sha": commit_sha,
            "branch": branch,
        }
        if event_name == "spec.regressed":
            total_failed = sum(int((ev.data or {}).get("failed_count") or 0) for ev in group)
            digest_data["total_failed_count"] = total_failed
            next_action = (
                f"Investigate {len(group)} regressed specs on branch '{branch or 'unknown'}'"
            )
        else:
            next_action = f"{len(group)} specs recovered and are green again"

        batched_by_event[event_name] = IncubatorEvent(
            event=event_name,
            project_slug=first.project_slug,
            spec_id=None,
            actor=first.actor,
            next_action=next_action,
            data=digest_data,
            timestamp=last.timestamp,
        )

    if not batched_by_event:
        return list(events)

    emitted_batches: set[str] = set()
    result: list[IncubatorEvent] = []
    for ev in events:
        if ev.event in batched_by_event:
            if ev.event not in emitted_batches:
                result.append(batched_by_event[ev.event])
                emitted_batches.add(ev.event)
        else:
            result.append(ev)
    return result


def _build_template_context(event: IncubatorEvent) -> dict[str, str]:
    data = event.data or {}
    status_val = str(data.get("status") or "")
    prev_status = str(data.get("previous_status") or "")
    if prev_status and status_val and prev_status != status_val:
        transition = f"{prev_status} -> {status_val}"
    else:
        transition = status_val
    spec_id_val = event.spec_id or ""
    if not spec_id_val and data.get("batched") and isinstance(data.get("spec_ids"), list):
        spec_id_val = _format_spec_ids_preview([str(s) for s in data["spec_ids"]])
    return {
        "event": event.event,
        "project": event.project_slug,
        "spec_id": spec_id_val,
        "title": str(data.get("title") or ""),
        "kind": str(data.get("kind") or ""),
        "status": status_val,
        "previous_status": prev_status,
        "status_transition": transition,
        "version": str(data.get("version") or ""),
        "provider": str(data.get("provider") or ""),
        "ref": str(data.get("ref") or ""),
        "url": str(data.get("url") or ""),
        "relation": str(data.get("relation") or ""),
        "actor": event.actor or "",
        "next_action": event.next_action or "",
        "timestamp": (
            event.timestamp.isoformat()
            if isinstance(event.timestamp, datetime)
            else str(event.timestamp)
        ),
    }


def _substitute_tokens(template: str, ctx: dict[str, str], *, json_escape: bool) -> str:
    rendered = template
    for key, raw_val in ctx.items():
        val = json.dumps(raw_val)[1:-1] if json_escape else raw_val
        rendered = rendered.replace(f"{{{{{key}}}}}", val)
    return rendered


def _format_human_summary(event: IncubatorEvent) -> str:
    data = event.data or {}
    if event.event == ROADMAP_SUMMARIZED_EVENT:
        return format_roadmap_summary_text(event.project_slug, data)
    if data.get("batched") and isinstance(data.get("spec_ids"), list):
        spec_ids = [str(s) for s in data["spec_ids"]]
        count = int(data.get("count") or len(spec_ids))
        header = f"[spechatch:{event.project_slug}] **{event.event}** — {count} specs"
        digest_meta: list[str] = []
        branch = data.get("branch")
        if branch:
            digest_meta.append(f"branch: {branch}")
        commit_sha = data.get("commit_sha")
        if commit_sha:
            digest_meta.append(f"commit: {str(commit_sha)[:7]}")
        if event.actor:
            digest_meta.append(f"by {event.actor}")
        digest_lines = [header]
        if digest_meta:
            digest_lines.append(" | ".join(digest_meta))
        if spec_ids:
            digest_lines.append(f"Specs ({count}): {_format_spec_ids_preview(spec_ids)}")
        if event.next_action:
            digest_lines.append(f"Next: {event.next_action}")
        return "\n".join(digest_lines)

    ctx = _build_template_context(event)
    title_part = f" — {ctx['title']}" if ctx["title"] else ""
    spec_part = f" `{ctx['spec_id']}`" if ctx["spec_id"] else ""
    status_display = (
        f"{ctx['previous_status']} → {ctx['status']}"
        if ctx["previous_status"] and ctx["status"] and ctx["previous_status"] != ctx["status"]
        else ctx["status"]
    )
    meta_bits: list[str] = []
    if ctx["kind"]:
        meta_bits.append(ctx["kind"])
    if status_display:
        meta_bits.append(f"status: {status_display}")
    if ctx["version"]:
        meta_bits.append(f"v{ctx['version']}")
    if ctx["actor"]:
        meta_bits.append(f"by {ctx['actor']}")
    header = f"[spechatch:{event.project_slug}] **{event.event}**{spec_part}{title_part}"
    details = " | ".join(meta_bits)
    extra_lines: list[str] = []
    rejected_list = (event.data or {}).get("rejected")
    if isinstance(rejected_list, list) and rejected_list:
        extra_lines.append(f"Rejected: {', '.join(str(x) for x in rejected_list)}")
    sup_by = (event.data or {}).get("superseded_by")
    if sup_by:
        extra_lines.append(f"Superseded by: {sup_by}")
    if ctx["provider"] or ctx["ref"] or ctx["url"]:
        link_bits = [bit for bit in (ctx["provider"], ctx["ref"]) if bit]
        rel_part = f" ({ctx['relation']})" if ctx["relation"] else ""
        url_part = f": {ctx['url']}" if ctx["url"] else ""
        extra_lines.append(f"Link: {' '.join(link_bits)}{rel_part}{url_part}")
    if event.next_action:
        extra_lines.append(f"Next: {event.next_action}")
    out_lines = [header]
    if details:
        out_lines.append(details)
    out_lines.extend(extra_lines)
    return "\n".join(out_lines)


def _build_teams_adaptive_card(
    event: IncubatorEvent,
    *,
    text_override: str | None = None,
) -> bytes:
    summary = text_override if text_override is not None else _format_human_summary(event)
    if text_override is not None:
        body_blocks: list[dict[str, object]] = [
            {
                "type": "TextBlock",
                "text": text_override,
                "wrap": True,
            }
        ]
    else:
        data = event.data or {}
        if event.event == ROADMAP_SUMMARIZED_EVENT:
            body_blocks = build_roadmap_summary_teams_blocks(event.project_slug, data)
        elif data.get("batched") and isinstance(data.get("spec_ids"), list):
            spec_ids = [str(s) for s in data["spec_ids"]]
            count = int(data.get("count") or len(spec_ids))
            heading = f"[{event.project_slug}] {event.event} — {count} specs"
            facts: list[dict[str, str]] = [
                {"title": "Event", "value": event.event},
                {"title": "Count", "value": str(count)},
            ]
            if data.get("branch"):
                facts.append({"title": "Branch", "value": str(data["branch"])})
            if data.get("commit_sha"):
                facts.append({"title": "Commit", "value": str(data["commit_sha"])[:7]})
            if spec_ids:
                facts.append({"title": "Specs", "value": _format_spec_ids_preview(spec_ids)})
            if event.actor:
                facts.append({"title": "Actor", "value": event.actor})
            if event.next_action:
                facts.append({"title": "Next", "value": event.next_action})
            body_blocks = [
                {
                    "type": "TextBlock",
                    "text": heading,
                    "weight": "Bolder",
                    "size": "Medium",
                    "wrap": True,
                },
                {
                    "type": "FactSet",
                    "facts": facts,
                },
            ]
        else:
            ctx = _build_template_context(event)
            if ctx["spec_id"] and ctx["title"]:
                heading = f"[{event.project_slug}] {ctx['spec_id']} — {ctx['title']}"
            elif ctx["spec_id"]:
                heading = f"[{event.project_slug}] {event.event} ({ctx['spec_id']})"
            else:
                heading = f"[{event.project_slug}] {event.event}"

            status_display = (
                f"{ctx['previous_status']} → {ctx['status']}"
                if ctx["previous_status"]
                and ctx["status"]
                and ctx["previous_status"] != ctx["status"]
                else ctx["status"]
            )
            facts = [{"title": "Event", "value": event.event}]
            if ctx["kind"]:
                facts.append({"title": "Kind", "value": ctx["kind"]})
            if status_display:
                facts.append({"title": "Status", "value": status_display})
            if ctx["version"]:
                facts.append({"title": "Version", "value": f"v{ctx['version']}"})
            if ctx["actor"]:
                facts.append({"title": "Actor", "value": ctx["actor"]})
            rejected_list = data.get("rejected")
            if isinstance(rejected_list, list) and rejected_list:
                facts.append(
                    {"title": "Rejected", "value": ", ".join(str(x) for x in rejected_list)}
                )
            sup_by = data.get("superseded_by")
            if sup_by:
                facts.append({"title": "Superseded By", "value": str(sup_by)})
            if ctx["provider"]:
                facts.append({"title": "Provider", "value": ctx["provider"]})
            if ctx["ref"]:
                facts.append({"title": "Ref", "value": ctx["ref"]})
            if ctx["relation"]:
                facts.append({"title": "Relation", "value": ctx["relation"]})
            if ctx["url"]:
                facts.append({"title": "URL", "value": ctx["url"]})
            if ctx["next_action"]:
                facts.append({"title": "Next", "value": ctx["next_action"]})

            body_blocks = [
                {
                    "type": "TextBlock",
                    "text": heading,
                    "weight": "Bolder",
                    "size": "Medium",
                    "wrap": True,
                },
                {
                    "type": "FactSet",
                    "facts": facts,
                },
            ]

    return json.dumps(
        {
            "type": "message",
            "text": summary,
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "contentUrl": None,
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": body_blocks,
                    },
                }
            ],
        }
    ).encode("utf-8")


def format_webhook_payload(
    event: IncubatorEvent,
    payload_format: str = "json",
    payload_template: str | None = None,
) -> bytes:
    """Serialize `event` using a custom template (if provided) or the built-in format preset."""
    fmt = (payload_format or "json").strip().lower()
    if payload_template and payload_template.strip():
        cleaned = payload_template.strip()
        ctx = _build_template_context(event)
        if cleaned.startswith(("{", "[")):
            rendered = _substitute_tokens(cleaned, ctx, json_escape=True)
            return rendered.encode("utf-8")
        rendered_text = _substitute_tokens(cleaned, ctx, json_escape=False)
        if fmt == "slack":
            return json.dumps({"text": rendered_text}).encode("utf-8")
        if fmt == "discord":
            return json.dumps({"content": rendered_text}).encode("utf-8")
        if fmt == "teams":
            return _build_teams_adaptive_card(event, text_override=rendered_text)
        return json.dumps({"text": rendered_text, "event": event.model_dump(mode="json")}).encode(
            "utf-8"
        )

    if fmt == "slack":
        summary = _format_human_summary(event).replace("**", "*")
        return json.dumps({"text": summary}).encode("utf-8")
    if fmt == "discord":
        return json.dumps({"content": _format_human_summary(event)}).encode("utf-8")
    if fmt == "teams":
        return _build_teams_adaptive_card(event)
    return event.model_dump_json().encode("utf-8")


def _prune_old_deliveries(session: Session, webhook_id: str) -> None:
    rows = list(
        session.exec(
            select(WebhookDelivery)
            .where(WebhookDelivery.webhook_id == webhook_id)
            .order_by(col(WebhookDelivery.delivered_at).desc(), col(WebhookDelivery.id).desc())
        ).all()
    )
    if len(rows) <= MAX_DELIVERIES_PER_WEBHOOK:
        return
    for stale in rows[MAX_DELIVERIES_PER_WEBHOOK:]:
        session.delete(stale)


def deliver_single_webhook(
    session: Session,
    hook: ProjectWebhook,
    event: IncubatorEvent,
    *,
    timeout: float = 3.0,
    max_retries: int = 2,
    backoff_seconds: float = 0.05,
) -> WebhookDelivery:
    """Deliver `event` to a single `ProjectWebhook` with bounded retries and DB delivery log."""
    body = format_webhook_payload(event, hook.payload_format, hook.payload_template)
    headers = {
        "Content-Type": "application/json",
        "X-Spechatch-Event": event.event,
    }
    if hook.secret:
        headers["X-Spechatch-Signature"] = sign_webhook_payload(hook.secret, body)

    status_code: int | None = None
    success = False
    error_msg: str | None = None
    attempts = 0
    start = time.perf_counter()

    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        req = urllib.request.Request(hook.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = getattr(resp, "status", None)
                if code is None and hasattr(resp, "getcode"):
                    code = resp.getcode()
                status_code = int(code) if code is not None else 200
                if 200 <= status_code < 300:
                    success = True
                    error_msg = None
                    break
                error_msg = f"HTTP {status_code}"
                if status_code < 500:
                    break
        except urllib.error.HTTPError as exc:
            status_code = int(exc.code)
            error_msg = f"HTTP {status_code}: {exc.reason}"
            if status_code < 500:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            status_code = None
            error_msg = str(exc)[:500]

        if attempt < max_retries and backoff_seconds > 0:
            time.sleep(backoff_seconds * (attempt + 1))

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    delivery = WebhookDelivery(
        id=new_id("whd"),
        webhook_id=hook.id,
        project_id=hook.project_id,
        event=event.event,
        spec_id=event.spec_id,
        status_code=status_code,
        success=success,
        latency_ms=elapsed_ms,
        attempts=attempts,
        error=error_msg[:512] if error_msg else None,
        delivered_at=datetime.now(UTC),
    )
    session.add(delivery)
    session.flush()
    _prune_old_deliveries(session, hook.id)
    session.commit()
    session.refresh(delivery)
    return delivery


def dispatch_webhooks(
    session: Session,
    project_id: str,
    event: IncubatorEvent,
    *,
    webhook_id: str | None = None,
    timeout: float = 3.0,
    max_retries: int = 2,
    backoff_seconds: float = 0.05,
) -> int:
    """Deliver `event` to matching active project webhooks (or a single `webhook_id`)."""
    stmt = select(ProjectWebhook).where(
        ProjectWebhook.project_id == project_id,
        ProjectWebhook.is_active == True,  # noqa: E712
    )
    if webhook_id is not None:
        stmt = stmt.where(ProjectWebhook.id == webhook_id)
    webhooks = list(session.exec(stmt).all())
    if not webhooks:
        return 0

    delivered = 0
    for hook in webhooks:
        if webhook_id is None:
            allowed_events = _parse_events(hook.events_json)
            if allowed_events and not any(
                pat == "*" or pat == event.event or fnmatch.fnmatch(event.event, pat)
                for pat in allowed_events
            ):
                continue
        rec = deliver_single_webhook(
            session,
            hook,
            event,
            timeout=timeout,
            max_retries=max_retries,
            backoff_seconds=backoff_seconds,
        )
        if rec.success:
            delivered += 1

    return delivered


def _dispatch_in_background(project_id: str, event: IncubatorEvent) -> None:
    try:
        engine = get_db_engine()
        with Session(engine) as bg_session:
            dispatch_webhooks(bg_session, project_id, event)
    except Exception:
        # Never crash FastAPI background worker on transient DB/network errors
        return


def schedule_webhook_dispatch(
    background_tasks: BackgroundTasks | None,
    session: Session,
    project_id: str,
    event: IncubatorEvent,
) -> None:
    """Schedule non-blocking webhook delivery via BackgroundTasks (or run directly if None)."""
    if background_tasks is not None:
        background_tasks.add_task(_dispatch_in_background, project_id, event)
    else:
        dispatch_webhooks(session, project_id, event)
