"""Temporal confirmation and shared latest-frame state."""
from __future__ import annotations

import threading
import time
from collections import deque

from .spanish_numbers import denomination_to_words


class TemporalAnnouncer:
    """Announce one stable banknote once, never every video frame."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.history = deque(maxlen=3)
        self.last_announced: int | None = None
        self.absent_since: float | None = None
        self.last_multiple_at = float("-inf")
        self.last_nudge_at = float("-inf")
        self.candidate_history = deque(maxlen=2)
        self.stable = False

    def update(self, result: dict) -> dict | None:
        now = self.clock()
        detections = result["detections"]
        candidates = result.get("candidates") or []
        current = detections[0]["denomination"] if len(detections) == 1 else None
        self.history.append(current)
        self.stable = bool(
            current is not None
            and len(self.history) >= 2
            and all(item == current for item in list(self.history)[-2:])
        )
        if not detections and candidates:
            self.candidate_history.append(True)
            if len(self.candidate_history) >= 2 and now - self.last_nudge_at >= 8:
                self.last_nudge_at = now
                return {
                    "text": "Veo un posible billete, pero no con suficiente confianza. Acércalo o mejora la luz.",
                    "kind": "nudge",
                }
        else:
            self.candidate_history.clear()
        if current is None and self.absent_since is None:
            self.absent_since = now
        if len(detections) > 1:
            if now - self.last_multiple_at >= 8:
                self.last_multiple_at = now
                return {"text": "Veo más de un billete. Preséntalos de a uno."}
            return None
        if current is None:
            return None
        if len(self.history) < 2 or any(item != current for item in list(self.history)[-2:]):
            return None
        returning_after_absence = (
            self.absent_since is not None and now - self.absent_since >= 2
        )
        self.absent_since = None
        if current == self.last_announced and not returning_after_absence:
            return None
        self.last_announced = current
        return {"text": f"Billete de {denomination_to_words(current)}."}


class FrameState:
    """Latest camera frame and result shared with agent tools."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jpeg: bytes | None = None
        self._result: dict | None = None
        self._persistent = False
        self.updated_at = 0.0

    def update(self, jpeg: bytes, result: dict, persistent=False) -> None:
        with self._lock:
            self._jpeg = bytes(jpeg)
            self._result = result
            self._persistent = persistent
            self.updated_at = time.monotonic()

    def snapshot(self, max_age=5.0) -> tuple[bytes | None, dict | None]:
        with self._lock:
            expired = not self._persistent and time.monotonic() - self.updated_at > max_age
            if self._result is None or expired:
                return self._jpeg, None
            return self._jpeg, self._result
