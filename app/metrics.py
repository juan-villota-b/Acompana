"""Append-only metrics for the local Acompaña product.

The store keeps a compact in-memory summary for the dashboard and writes each
event as one JSON line so the raw data can be exported for evaluation.  It is
deliberately dependency-free: a JSONL file is easy to inspect on an Orange Pi
and survives a restart without a database.
"""
from __future__ import annotations

import csv
import io
import json
import os
import statistics
import threading
import time
from collections import Counter, deque
from pathlib import Path

MAX_SAMPLES = 4_000
MAX_RECENT = 120
MAX_TEXT = 500


def _number(value, default=None):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number or number in {float("inf"), float("-inf")}:
        return default
    return number


def _clean(value, depth: int = 0):
    if depth > 2:
        return str(value)[:MAX_TEXT]
    if isinstance(value, dict):
        return {
            str(key)[:40]: _clean(item, depth + 1)
            for key, item in list(value.items())[:30]
        }
    if isinstance(value, (list, tuple)):
        return [_clean(item, depth + 1) for item in list(value)[:30]]
    if isinstance(value, str):
        return value[:MAX_TEXT]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:MAX_TEXT]


class MetricsStore:
    """Thread-safe JSONL event log plus rolling aggregates."""

    def __init__(self, path: Path | None = None, enabled: bool = True) -> None:
        self.path = path
        self.enabled = enabled
        self._lock = threading.Lock()
        self._counts: Counter = Counter()
        self._samples: dict[str, deque[float]] = {}
        self._counters: dict[str, Counter] = {}
        self._recent: deque[dict] = deque(maxlen=MAX_RECENT)
        self._started_at = time.time()
        self._last_vision = 0.0
        self._load()

    def record(self, event: str, **data) -> None:
        if not self.enabled:
            return
        clean = {str(key)[:40]: _clean(value) for key, value in data.items()}
        now = time.time()
        payload = {"ts": now, "event": str(event)[:40], **clean}
        with self._lock:
            self._apply(payload)
            if self.path:
                try:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    with self.path.open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
                except OSError:
                    pass

    def record_vision(self, result: dict, threshold: float, persistent: bool = False) -> None:
        """Record meaningful vision frames without flooding the log at 6 fps."""
        now = time.monotonic()
        detections = result.get("detections") or []
        candidates = result.get("candidates") or []
        if not detections and not candidates and now - self._last_vision < 10.0:
            return
        self._last_vision = now
        top = detections[0] if detections else candidates[0] if candidates else None
        self.record(
            "vision",
            ms=result.get("inference_ms"),
            status=result.get("status"),
            detections=len(detections),
            candidates=len(candidates),
            denomination=top.get("denomination") if top else None,
            confidence=top.get("confidence") if top else None,
            box_px=top.get("box_px") if top else None,
            threshold=threshold,
            persistent=bool(persistent),
        )

    def record_ui(self, name: str, **data) -> None:
        self.record("ui", name=str(name)[:60], **data)

    def snapshot(self, window: str = "all", limit: int = 20) -> dict:
        if window in {"hour", "today"}:
            events = self._read_events(window)
        else:
            with self._lock:
                events = None
        if events is not None:
            counts: Counter = Counter()
            samples: dict[str, deque[float]] = {}
            counters: dict[str, Counter] = {}
            recent: deque[dict] = deque(maxlen=MAX_RECENT)
            for event in events:
                self._apply_into(event, counts, samples, counters, recent)
            with self._lock:
                return self._build_snapshot(counts, samples, counters, recent, limit)
        with self._lock:
            return self._build_snapshot(
                self._counts, self._samples, self._counters, self._recent, limit
            )

    def export_csv(self) -> str:
        events = self._read_events("all")
        keys: list[str] = []
        for event in events:
            for key in event:
                if key not in keys:
                    keys.append(key)
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        for event in events:
            writer.writerow(
                {
                    key: json.dumps(value, ensure_ascii=False)
                    if isinstance(value, (dict, list))
                    else value
                    for key, value in event.items()
                }
            )
        return buffer.getvalue()

    def export_json(self) -> str:
        return json.dumps(
            {
                "generated_at": time.time(),
                "summary": self.snapshot(limit=MAX_RECENT),
                "events": self._read_events("all"),
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n"

    def reset(self) -> None:
        with self._lock:
            self._counts = Counter()
            self._samples = {}
            self._counters = {}
            self._recent.clear()
            self._started_at = time.time()
            self._last_vision = 0.0
            if self.path:
                try:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    self.path.write_text("", encoding="utf-8")
                except OSError:
                    pass

    def _apply(self, event: dict) -> None:
        self._apply_into(
            event, self._counts, self._samples, self._counters, self._recent
        )

    def _apply_into(self, event, counts, samples, counters, recent) -> None:
        name = str(event.get("event") or "unknown")
        counts[name] += 1
        ms = _number(event.get("ms"))
        if ms is not None:
            samples.setdefault(name, deque(maxlen=MAX_SAMPLES)).append(ms)
        if name == "asr":
            final_ms = _number(event.get("final_ms"))
            if final_ms is not None:
                samples.setdefault("asr_final", deque(maxlen=MAX_SAMPLES)).append(final_ms)
                counts["asr_final"] += 1
        if name == "vision":
            counters.setdefault("vision_detections", Counter())["total"] += int(
                event.get("detections") or 0
            )
            counters.setdefault("vision_candidates", Counter())["total"] += int(
                event.get("candidates") or 0
            )
            if event.get("status") == "single":
                counters.setdefault("vision_announced", Counter())["total"] += 1
        for key in ("action", "source", "status", "name", "denomination", "view", "ok"):
            value = event.get(key)
            if value is None:
                continue
            bucket = counters.setdefault(key, Counter())
            bucket[str(value)[:80]] += 1
        recent.append(event)

    def _build_snapshot(self, counts, samples, counters, recent, limit) -> dict:
        def stats(name: str) -> dict:
            values = list(samples.get(name, ()))
            if not values:
                return {"count": counts.get(name, 0), "avg_ms": None, "p50_ms": None, "p95_ms": None}
            ordered = sorted(values)
            p95_index = min(len(ordered) - 1, max(0, int(round(0.95 * (len(ordered) - 1)))))
            return {
                "count": counts.get(name, len(values)),
                "avg_ms": round(statistics.fmean(values), 2),
                "p50_ms": round(statistics.median(values), 2),
                "p95_ms": round(ordered[p95_index], 2),
                "min_ms": round(ordered[0], 2),
                "max_ms": round(ordered[-1], 2),
            }

        def bucket(name: str) -> dict:
            return dict(counters.get(name, {}))

        vision_confidences = [
            _number(event.get("confidence"))
            for event in recent
            if event.get("event") == "vision" and _number(event.get("confidence")) is not None
        ]
        vision_confidences = [value for value in vision_confidences if value is not None]
        return {
            "generated_at": time.time(),
            "started_at": self._started_at,
            "uptime_s": round(time.time() - self._started_at, 1),
            "totals": {
                "events": sum(counts.values()),
                "agent_calls": counts.get("agent", 0),
                "vision_frames": counts.get("vision", 0),
                "asr_finals": counts.get("asr", 0),
                "tts_calls": counts.get("tts", 0),
                "ui_events": counts.get("ui", 0),
                "self_tests": counts.get("self_test", 0),
            },
            "agent": {**stats("agent"), "actions": bucket("action"), "sources": bucket("source"), "ok": bucket("ok")},
            "vision": {
                **stats("vision"),
                "denominations": bucket("denomination"),
                "statuses": bucket("status"),
                "detections_total": int(
                    counters.get("vision_detections", {}).get("total", 0)
                ),
                "candidates_total": int(
                    counters.get("vision_candidates", {}).get("total", 0)
                ),
                "announced_total": int(
                    counters.get("vision_announced", {}).get("total", 0)
                ),
                "confidence_avg": round(statistics.fmean(vision_confidences), 4)
                if vision_confidences
                else None,
                "confidence_p95": round(
                    sorted(vision_confidences)[
                        min(
                            len(vision_confidences) - 1,
                            max(0, int(round(0.95 * (len(vision_confidences) - 1)))),
                        )
                    ],
                    4,
                )
                if vision_confidences
                else None,
            },
            "asr": stats("asr"),
            "asr_final": stats("asr_final"),
            "tts": stats("tts"),
            "ui": {"names": bucket("name"), "views": bucket("view"), "ok": bucket("ok")},
            "recent": list(recent)[-max(1, min(int(limit), 100)) :][::-1],
        }

    def _read_events(self, window: str) -> list[dict]:
        if not self.path or not self.path.is_file():
            return []
        now = time.time()
        cutoff = now - 3_600 if window == "hour" else (
            now - (now % 86_400) if window == "today" else 0
        )
        events: list[dict] = []
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(event, dict):
                        continue
                    timestamp = _number(event.get("ts"), 0) or 0
                    if cutoff and timestamp < cutoff:
                        continue
                    events.append(event)
                    if len(events) > 50_000:
                        events = events[-50_000:]
        except OSError:
            return []
        return events

    def _load(self) -> None:
        if not self.path or not self.path.is_file():
            return
        for event in self._read_events("all"):
            self._apply(event)
