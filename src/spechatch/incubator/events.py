"""In-process typed SSE event bus for real-time project coordination notifications."""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from datetime import UTC, datetime
from typing import Any

from spechatch.incubator.models import IncubatorEvent


class ProjectEventBus:
    """Thread-safe pub/sub event bus with a bounded per-project replay buffer."""

    def __init__(self, *, history_limit: int = 50) -> None:
        self._lock = threading.Lock()
        self._history_limit = history_limit
        self._history: dict[str, deque[IncubatorEvent]] = {}
        self._subscribers: dict[
            str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[IncubatorEvent | None]]]
        ] = {}
        self._shutting_down = False

    @property
    def is_shutting_down(self) -> bool:
        """Return True once `close_all()` has signaled server shutdown."""
        with self._lock:
            return self._shutting_down

    def reopen(self) -> None:
        """Reset shutdown state when the Incubator server starts up."""
        with self._lock:
            self._shutting_down = False

    def close_all(self) -> None:
        """Signal all active SSE subscribers to close immediately on server shutdown."""
        with self._lock:
            self._shutting_down = True
            all_subs = [sub for subs in self._subscribers.values() for sub in subs]

        for loop, queue in all_subs:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, None)
            except RuntimeError:
                pass

    def publish(
        self,
        *,
        event: str,
        project_slug: str,
        spec_id: str | None = None,
        actor: str = "system",
        next_action: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> IncubatorEvent:
        """Publish a typed coordination event to all live subscribers for `project_slug`."""
        payload = IncubatorEvent(
            event=event,
            project_slug=project_slug,
            spec_id=spec_id,
            actor=actor,
            next_action=next_action,
            data=data or {},
            timestamp=datetime.now(UTC),
        )
        with self._lock:
            buf = self._history.setdefault(project_slug, deque(maxlen=self._history_limit))
            buf.append(payload)
            subs = list(self._subscribers.get(project_slug, ()))

        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, payload)
            except RuntimeError:
                pass
        return payload

    def recent(self, project_slug: str, *, limit: int = 20) -> list[IncubatorEvent]:
        """Return the most recent events buffered for `project_slug`."""
        with self._lock:
            buf = self._history.get(project_slug)
            if not buf:
                return []
            items = list(buf)
        return items[-limit:] if limit > 0 else []

    def subscribe(self, project_slug: str) -> asyncio.Queue[IncubatorEvent | None]:
        """Register an async queue for live events on `project_slug`."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[IncubatorEvent | None] = asyncio.Queue()
        with self._lock:
            if self._shutting_down:
                queue.put_nowait(None)
                return queue
            self._subscribers.setdefault(project_slug, []).append((loop, queue))
        return queue

    def unsubscribe(self, project_slug: str, queue: asyncio.Queue[IncubatorEvent | None]) -> None:
        """Remove a subscriber queue."""
        with self._lock:
            subs = self._subscribers.get(project_slug)
            if not subs:
                return
            self._subscribers[project_slug] = [(lp, q) for lp, q in subs if q is not queue]

    def clear(self) -> None:
        """Clear buffered history, subscribers, and shutdown flag (used in test teardown)."""
        with self._lock:
            self._history.clear()
            self._subscribers.clear()
            self._shutting_down = False


_EVENT_BUS = ProjectEventBus()


def get_event_bus() -> ProjectEventBus:
    """Return the global in-process project event bus."""
    return _EVENT_BUS
