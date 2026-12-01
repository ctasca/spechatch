"""Filtered actionable webhook dispatcher with payload presets, retries, delivery logs, and HMAC-SHA256 signing."""

from __future__ import annotations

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


def _format_human_summary(event: IncubatorEvent) -> str:
    spec_part = f" `{event.spec_id}`" if event.spec_id else ""
    actor_part = f" by `{event.actor}`" if event.actor else ""
    next_part = f" — next: {event.next_action}" if event.next_action else ""
    return f"[spechatch:{event.project_slug}] **{event.event}**{spec_part}{actor_part}{next_part}"


def format_webhook_payload(event: IncubatorEvent, payload_format: str = "json") -> bytes:
    """Serialize `event` according to the requested webhook payload preset."""
    fmt = (payload_format or "json").strip().lower()
    if fmt == "slack":
        summary = _format_human_summary(event).replace("**", "*")
        return json.dumps({"text": summary}).encode("utf-8")
    if fmt == "discord":
        return json.dumps({"content": _format_human_summary(event)}).encode("utf-8")
    if fmt == "teams":
        summary = _format_human_summary(event)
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
                            "body": [
                                {
                                    "type": "TextBlock",
                                    "text": summary,
                                    "wrap": True,
                                }
                            ],
                        },
                    }
                ],
            }
        ).encode("utf-8")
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
    body = format_webhook_payload(event, hook.payload_format)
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
    timeout: float = 3.0,
    max_retries: int = 2,
    backoff_seconds: float = 0.05,
) -> int:
    """Deliver `event` to all matching active project webhooks. Returns succeeded count."""
    webhooks = list(
        session.exec(
            select(ProjectWebhook).where(
                ProjectWebhook.project_id == project_id,
                ProjectWebhook.is_active == True,  # noqa: E712
            )
        ).all()
    )
    if not webhooks:
        return 0

    delivered = 0
    for hook in webhooks:
        allowed_events = _parse_events(hook.events_json)
        if allowed_events and "*" not in allowed_events and event.event not in allowed_events:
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
