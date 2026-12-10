"""Zero-dependency terminal progress spinner with live elapsed timer on stderr."""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from typing import TextIO

from spechatch.settings import load_settings

_BRAILLE_FRAMES: tuple[str, ...] = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
_ASCII_FRAMES: tuple[str, ...] = ("|", "/", "-", "\\")


def _supports_utf8(stream: TextIO) -> bool:
    encoding = getattr(stream, "encoding", None) or ""
    return "utf" in encoding.lower()


def _is_truthy_env(name: str) -> bool:
    val = os.environ.get(name, "").strip().lower()
    return val in ("1", "true", "yes", "on")


def should_enable_spinner(
    *,
    stream: TextIO | None = None,
    no_spinner: bool = False,
    enabled: bool = True,
) -> bool:
    """Return True only when interactive stderr output is appropriate."""
    if not enabled or no_spinner:
        return False
    target = stream if stream is not None else sys.stderr
    isatty = getattr(target, "isatty", None)
    if not callable(isatty) or not isatty():
        return False
    if _is_truthy_env("CI"):
        return False
    return os.environ.get("TERM", "").strip().lower() != "dumb"


class Spinner:
    """Context manager rendering an animated spinner + elapsed timer to `stderr`."""

    def __init__(
        self,
        message: str,
        *,
        stream: TextIO | None = None,
        enabled: bool = True,
        interval: float = 0.1,
    ) -> None:
        self._message = message
        self._stream: TextIO = stream if stream is not None else sys.stderr
        self._enabled = enabled
        self._interval = max(0.01, interval)
        self._frames = _BRAILLE_FRAMES if _supports_utf8(self._stream) else _ASCII_FRAMES
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._start_time = 0.0
        self._last_len = 0

    @property
    def active(self) -> bool:
        """Whether the spinner is currently running."""
        return self._thread is not None and self._thread.is_alive()

    def update(self, message: str) -> None:
        """Update the displayed status message thread-safely."""
        with self._lock:
            self._message = message

    def _render_once(self, frame_idx: int) -> None:
        elapsed = int(time.monotonic() - self._start_time)
        with self._lock:
            msg = self._message
        frame = self._frames[frame_idx % len(self._frames)]
        line = f"{frame} {msg} ({elapsed}s)"
        pad = max(0, self._last_len - len(line))
        self._last_len = max(self._last_len, len(line))
        try:
            self._stream.write(f"\r{line}{' ' * pad}")
            self._stream.flush()
        except OSError:
            pass

    def _clear_line(self) -> None:
        if self._last_len <= 0:
            return
        try:
            self._stream.write(f"\r{' ' * self._last_len}\r")
            self._stream.flush()
        except OSError:
            pass
        self._last_len = 0

    def _run(self) -> None:
        idx = 0
        while not self._stop_event.is_set():
            self._render_once(idx)
            idx += 1
            if self._stop_event.wait(self._interval):
                break

    def __enter__(self) -> Spinner:
        if not self._enabled:
            return self
        self._start_time = time.monotonic()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="spechatch-spinner", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if not self._enabled:
            return
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        self._clear_line()


def cli_spinner(
    message: str,
    *,
    cwd: Path | None = None,
    global_env: Path | None = None,
    enabled: bool = True,
    stream: TextIO | None = None,
    interval: float = 0.1,
) -> Spinner:
    """Create a CLI `Spinner` honoring `SPECHATCH_NO_SPINNER`, `CI`, `TERM`, and TTY detection."""
    no_spinner = False
    if enabled:
        try:
            no_spinner = bool(load_settings(cwd=cwd, global_env=global_env).no_spinner)
        except Exception:
            no_spinner = False
    target = stream if stream is not None else sys.stderr
    should_run = should_enable_spinner(stream=target, no_spinner=no_spinner, enabled=enabled)
    return Spinner(message, stream=target, enabled=should_run, interval=interval)
