"""Filtered actionable webhook dispatcher with optional HMAC-SHA256 signing."""

from __future__ import annotations

import hashlib
import hmac
import urllib.error
import urllib.request

from sqlmodel import Session, select

from spechatch.incubator.models import IncubatorEvent, ProjectWebhook
from spechatch.incubator.routes_ledger import parse_json_list


def sign_webhook_payload(secret: str, body: bytes) -> str:
    """Compute `sha256=<hex>` HMAC signature for a webhook request body."""
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def dispatch_webhooks(
    session: Session,
    project_id: str,
    event: IncubatorEvent,
    *,
    timeout: float = 3.0,
) -> int:
    """Deliver `event` to all matching active project webhooks. Returns delivered count."""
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

    body = event.model_dump_json().encode("utf-8")
    delivered = 0
    for hook in webhooks:
        allowed_events = parse_json_list(hook.events_json)
        if allowed_events and "*" not in allowed_events and event.event not in allowed_events:
            continue

        headers = {
            "Content-Type": "application/json",
            "X-Spechatch-Event": event.event,
        }
        if hook.secret:
            headers["X-Spechatch-Signature"] = sign_webhook_payload(hook.secret, body)

        req = urllib.request.Request(hook.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout):
                delivered += 1
        except (urllib.error.URLError, TimeoutError, OSError):
            # Best-effort delivery; never fail the triggering API transaction
            continue

    return delivered
