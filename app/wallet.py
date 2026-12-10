"""Daily cash wallet: opening balance, additions and a small audit trail."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

MAX_MOVEMENTS = 200


@dataclass
class WalletMovement:
    id: int
    at: float
    kind: str
    amount: int
    balance_after: int
    source: str = "manual"
    bills: dict[int, int] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "at": self.at,
            "kind": self.kind,
            "amount": self.amount,
            "balance_after": self.balance_after,
            "source": self.source,
            "bills": {str(key): value for key, value in self.bills.items()},
        }


class WalletStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._opening_cash = 0
        self._opening_at = 0.0
        self._next_id = 1
        self._movements: list[WalletMovement] = []
        self._load()

    def open_cash(
        self,
        amount: int,
        now: float | None = None,
        source: str = "manual",
        bills: dict[int, int] | None = None,
    ) -> dict:
        now = time.time() if now is None else now
        with self._lock:
            previous = self._opening_cash
            self._opening_cash = max(0, int(amount))
            self._opening_at = now
            if self._opening_cash:
                self._record("open", self._opening_cash - previous, source, bills or {}, now)
            self._save()
            return self._summary_locked(None, now)

    def add_cash(
        self,
        amount: int,
        now: float | None = None,
        source: str = "manual",
        bills: dict[int, int] | None = None,
    ) -> dict:
        now = time.time() if now is None else now
        value = max(0, int(amount))
        with self._lock:
            opened_today = self._opening_at > 0 and _same_day(self._opening_at, now)
            if opened_today:
                self._opening_cash += value
                self._record("add", value, source, bills or {}, now)
            else:
                self._opening_cash = value
                self._opening_at = now
                self._record("open", value, source, bills or {}, now)
            self._save()
            return self._summary_locked(None, now)

    def reset(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        with self._lock:
            previous = self._opening_cash
            was_open = self._opening_at > 0
            self._opening_cash = 0
            self._opening_at = 0.0
            if was_open:
                self._record("reset", -previous, "manual", {}, now)
            self._save()
            return self._summary_locked(None, now)

    def history(self, limit: int = 20) -> list[dict]:
        with self._lock:
            return [item.as_dict() for item in self._movements[-max(0, limit) :]]

    def summary(self, expenses, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        with self._lock:
            return self._summary_locked(expenses, now)

    def _summary_locked(self, expenses, now: float) -> dict:
        opened_today = self._opening_at > 0 and _same_day(self._opening_at, now)
        spent = 0
        purchases = 0
        if expenses is not None and opened_today:
            today = expenses.today(now)
            spent = sum(item.amount for item in today)
            purchases = len(today)
        opening = self._opening_cash if opened_today else 0
        return {
            "opening_cash": opening,
            "spent": spent,
            "remaining": opening - spent if opened_today else 0,
            "purchases": purchases,
            "opened_at": self._opening_at if opened_today else 0.0,
        }

    def _record(
        self,
        kind: str,
        amount: int,
        source: str,
        bills: dict[int, int],
        now: float,
    ) -> None:
        self._movements.append(
            WalletMovement(
                id=self._next_id,
                at=now,
                kind=kind,
                amount=int(amount),
                balance_after=self._opening_cash,
                source=source,
                bills={int(key): int(value) for key, value in bills.items() if int(value) > 0},
            )
        )
        self._next_id += 1
        if len(self._movements) > MAX_MOVEMENTS:
            self._movements = self._movements[-MAX_MOVEMENTS:]

    def _load(self) -> None:
        if not self.path or not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            self._opening_cash = int(payload.get("opening_cash", 0))
            self._opening_at = float(payload.get("opening_at", 0))
            self._movements = [
                WalletMovement(
                    id=int(item["id"]),
                    at=float(item["at"]),
                    kind=str(item["kind"]),
                    amount=int(item["amount"]),
                    balance_after=int(item["balance_after"]),
                    source=str(item.get("source", "manual")),
                    bills={
                        int(key): int(value)
                        for key, value in (item.get("bills") or {}).items()
                    },
                )
                for item in payload.get("movements", [])
                if item.get("id") is not None
            ]
            self._next_id = max((item.id for item in self._movements), default=0) + 1
        except (OSError, ValueError, TypeError, KeyError):
            self._opening_cash = 0
            self._opening_at = 0.0
            self._movements = []

    def _save(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(
                    {
                        "opening_cash": self._opening_cash,
                        "opening_at": self._opening_at,
                        "movements": [item.as_dict() for item in self._movements],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass


def _same_day(left: float, right: float) -> bool:
    return datetime.fromtimestamp(left).date() == datetime.fromtimestamp(right).date()
