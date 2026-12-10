"""Local, deterministic counting ledger and reminders for Acompaña.

Both stores are plain JSON on disk so a blind user keeps their count and
reminders across reloads without any cloud account.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

DENOMINATIONS = (1_000, 2_000, 5_000, 10_000, 20_000, 50_000, 100_000)
ABSENCE_GAP = 0.6
MIN_REPEAT_GAP = 0.6


@dataclass(frozen=True)
class CountUpdate:
    added: int | None
    total: int
    count: int
    by_denomination: dict[int, int]
    counting: bool

    def as_dict(self) -> dict:
        return {
            "added": self.added,
            "total": self.total,
            "count": self.count,
            "by_denomination": {str(k): v for k, v in self.by_denomination.items()},
            "counting": self.counting,
        }


def _empty_update(counting: bool, entries: list[dict] | None = None) -> CountUpdate:
    entries = entries or []
    by_denomination: dict[int, int] = {}
    for entry in entries:
        value = int(entry["denomination"])
        by_denomination[value] = by_denomination.get(value, 0) + 1
    return CountUpdate(
        added=None,
        total=sum(value * count for value, count in by_denomination.items()),
        count=len(entries),
        by_denomination=by_denomination,
        counting=counting,
    )


class CountLedger:
    """Counts one banknote per presentation, avoiding duplicate frames."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._entries: list[dict] = []
        self._counting = False
        self._present: tuple[int, ...] | None = None
        self._last_seen = 0.0
        self._last_add = 0.0
        self._ambiguous = False
        self._load()

    @property
    def counting(self) -> bool:
        with self._lock:
            return self._counting

    def start(self) -> CountUpdate:
        with self._lock:
            self._entries = []
            self._counting = True
            self._present = None
            self._ambiguous = False
            self._last_seen = 0.0
            self._last_add = 0.0
            self._save()
            return _empty_update(True, self._entries)

    def stop(self) -> CountUpdate:
        with self._lock:
            self._counting = False
            self._present = None
            self._ambiguous = False
            self._save()
            return _empty_update(False, self._entries)

    def observe(self, denominations: list[int], now: float | None = None) -> CountUpdate:
        """Register a new presentation. Repeated frames of the same bill are ignored."""
        now = time.monotonic() if now is None else now
        values = tuple(sorted(int(value) for value in denominations))
        with self._lock:
            if not self._counting:
                return _empty_update(False, self._entries)

            if not values:
                if self._present is not None and now - self._last_seen >= ABSENCE_GAP:
                    self._present = None
                    self._ambiguous = False
                return _empty_update(True, self._entries)

            self._last_seen = now
            if len(values) != 1:
                self._present = values
                self._ambiguous = True
                return _empty_update(True, self._entries)

            value = values[0]
            if value not in DENOMINATIONS:
                return _empty_update(True, self._entries)

            new_presentation = self._present is None
            changed = self._present is not None and self._present != values
            if self._ambiguous:
                new_presentation = False
            if not new_presentation and not changed:
                return _empty_update(True, self._entries)
            if now - self._last_add < MIN_REPEAT_GAP:
                self._present = values
                return _empty_update(True, self._entries)

            self._present = values
            self._ambiguous = False
            self._entries.append({"denomination": value, "at": time.time()})
            if len(self._entries) > 2_000:
                self._entries = self._entries[-2_000:]
            self._last_add = now
            self._save()
            update = _empty_update(True, self._entries)
            return CountUpdate(
                added=value,
                total=update.total,
                count=update.count,
                by_denomination=update.by_denomination,
                counting=True,
            )

    def add_manual(self, denomination: int) -> CountUpdate:
        """Count the bill in front of the camera even if it is the same value.

        The normal ``observe`` path waits for the bill to leave the frame; this
        method is the explicit "count this one" action used by the keyboard
        shortcut and the count-mode button, so two equal bills can be counted
        back to back without waiting for a full absence.
        """
        value = int(denomination)
        with self._lock:
            if not self._counting or value not in DENOMINATIONS:
                return _empty_update(self._counting, self._entries)
            now = time.monotonic()
            self._entries.append({"denomination": value, "at": time.time()})
            if len(self._entries) > 2_000:
                self._entries = self._entries[-2_000:]
            self._present = (value,)
            self._ambiguous = False
            self._last_seen = now
            self._last_add = now
            self._save()
            update = _empty_update(True, self._entries)
            return CountUpdate(
                added=value,
                total=update.total,
                count=update.count,
                by_denomination=update.by_denomination,
                counting=True,
            )

    def undo(self) -> CountUpdate:
        with self._lock:
            if self._entries:
                self._entries.pop()
                self._save()
            return _empty_update(self._counting, self._entries)

    def reset(self) -> CountUpdate:
        with self._lock:
            self._entries = []
            self._present = None
            self._ambiguous = False
            self._save()
            return _empty_update(self._counting, self._entries)

    def snapshot(self) -> CountUpdate:
        with self._lock:
            return _empty_update(self._counting, self._entries)

    def _load(self) -> None:
        if not self.path or not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            entries = payload.get("entries", [])
            self._entries = [
                entry
                for entry in entries
                if isinstance(entry, dict) and int(entry.get("denomination", 0)) in DENOMINATIONS
            ][-2_000:]
        except (OSError, ValueError, TypeError):
            self._entries = []

    def _save(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps({"entries": self._entries, "updated_at": time.time()}, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass


@dataclass
class Reminder:
    id: int
    text: str
    due_at: float
    kind: str = "recordatorio"

    def as_dict(self) -> dict:
        return {"id": self.id, "text": self.text, "due_at": self.due_at, "kind": self.kind}


@dataclass
class ReminderStore:
    path: Path | None = None
    _items: list[Reminder] = field(default_factory=list)
    _next_id: int = 1

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._load()

    def add(
        self,
        text: str,
        delay_seconds: float,
        now: float | None = None,
        kind: str = "recordatorio",
    ) -> Reminder:
        now = time.time() if now is None else now
        return self.add_at(text, now + max(1.0, delay_seconds), kind=kind)

    def add_at(
        self,
        text: str,
        due_at: float,
        kind: str = "recordatorio",
    ) -> Reminder:
        with self._lock:
            reminder = Reminder(
                self._next_id,
                text.strip() or "Recordatorio",
                float(due_at),
                kind if kind in {"recordatorio", "alarma", "temporizador"} else "recordatorio",
            )
            self._next_id += 1
            self._items.append(reminder)
            self._save()
            return reminder

    def due(self, now: float | None = None, limit: int = 5) -> list[Reminder]:
        now = time.time() if now is None else now
        with self._lock:
            ready = sorted(
                (item for item in self._items if item.due_at <= now),
                key=lambda item: item.due_at,
            )[:limit]
            if ready:
                delivered = {item.id for item in ready}
                self._items = [item for item in self._items if item.id not in delivered]
                self._save()
            return ready

    def pending(self) -> list[Reminder]:
        with self._lock:
            return sorted(self._items, key=lambda item: item.due_at)

    def cancel_matching(self, query: str) -> list[Reminder]:
        needle = " ".join(query.lower().split())
        with self._lock:
            if not needle:
                return []
            matches = [item for item in self._items if needle in item.text.lower()]
            if matches:
                removed = {item.id for item in matches}
                self._items = [item for item in self._items if item.id not in removed]
                self._save()
            return matches

    def cancel_id(self, reminder_id: int) -> Reminder | None:
        with self._lock:
            for item in self._items:
                if item.id == reminder_id:
                    self._items = [other for other in self._items if other.id != reminder_id]
                    self._save()
                    return item
            return None

    def reschedule_matching(
        self, query: str, due_at: float, kind: str | None = None
    ) -> list[Reminder]:
        needle = " ".join(query.lower().split())
        with self._lock:
            matches = [
                item
                for item in self._items
                if (not needle or needle in item.text.lower())
                and (kind is None or item.kind == kind)
            ]
            for item in matches:
                item.due_at = float(due_at)
            if matches:
                self._save()
            return matches

    def clear(self) -> int:
        with self._lock:
            count = len(self._items)
            self._items = []
            self._save()
            return count

    def clear_today(self, now: float | None = None) -> int:
        now = time.time() if now is None else now
        day = datetime.fromtimestamp(now).date()
        with self._lock:
            before = len(self._items)
            self._items = [
                item for item in self._items
                if datetime.fromtimestamp(item.at).date() != day
            ]
            self._save()
            return before - len(self._items)

    def _load(self) -> None:
        if not self.path or not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            items = []
            for item in payload.get("reminders", []):
                if not (item.get("id") and item.get("text") and item.get("due_at")):
                    continue
                kind = str(item.get("kind") or "recordatorio")
                items.append(
                    Reminder(
                        int(item["id"]),
                        str(item["text"]),
                        float(item["due_at"]),
                        kind if kind in {"recordatorio", "alarma", "temporizador"} else "recordatorio",
                    )
                )
            self._items = items
            self._next_id = max((item.id for item in self._items), default=0) + 1
        except (OSError, ValueError, TypeError, KeyError):
            self._items = []

    def _save(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(
                    {"reminders": [item.as_dict() for item in self._items]},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass


@dataclass
class Expense:
    id: int
    amount: int
    concept: str
    at: float

    def as_dict(self) -> dict:
        return {"id": self.id, "amount": self.amount, "concept": self.concept, "at": self.at}


@dataclass
class ExpenseStore:
    path: Path | None = None
    _items: list[Expense] = field(default_factory=list)
    _next_id: int = 1

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._load()

    def add(self, amount: int, concept: str, now: float | None = None) -> Expense:
        now = time.time() if now is None else now
        with self._lock:
            expense = Expense(
                self._next_id,
                int(amount),
                " ".join(concept.split()).strip() or "gasto",
                now,
            )
            self._next_id += 1
            self._items.append(expense)
            if len(self._items) > 5_000:
                self._items = self._items[-5_000:]
            self._save()
            return expense

    def today(self, now: float | None = None) -> list[Expense]:
        now = time.time() if now is None else now
        day = datetime.fromtimestamp(now).date()
        with self._lock:
            return [item for item in self._items if datetime.fromtimestamp(item.at).date() == day]

    def clear(self) -> int:
        with self._lock:
            count = len(self._items)
            self._items = []
            self._save()
            return count

    def clear_today(self, now: float | None = None) -> int:
        now = time.time() if now is None else now
        day = datetime.fromtimestamp(now).date()
        with self._lock:
            before = len(self._items)
            self._items = [
                item for item in self._items
                if datetime.fromtimestamp(item.at).date() != day
            ]
            self._save()
            return before - len(self._items)

    def _load(self) -> None:
        if not self.path or not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            self._items = [
                Expense(int(item["id"]), int(item["amount"]), str(item["concept"]), float(item["at"]))
                for item in payload.get("expenses", [])
                if item.get("id") and item.get("amount") is not None and item.get("concept")
            ]
            self._next_id = max((item.id for item in self._items), default=0) + 1
        except (OSError, ValueError, TypeError, KeyError):
            self._items = []

    def _save(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(
                    {"expenses": [item.as_dict() for item in self._items]},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass
