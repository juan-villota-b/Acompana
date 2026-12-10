"""Local text intent router, parity with Eco Android's `IntentRouter.kt`.

The model is the same JSON exported for the phone: word + char 3-5 gram
TF-IDF and a logistic-regression head. It only selects a tool; money, time,
counting and reminders stay deterministic.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import numpy as np

CRITICAL = {
    "wallet_open",
    "wallet_summary",
    "wallet_reset",
    "expense_add",
    "expense_total",
    "expense_list",
    "reminder",
    "reminder_clock",
    "reminder_list",
    "reminder_cancel",
    "count_start",
    "count_add",
    "count_stop",
    "count_total",
    "math",
    "percent",
    "change",
    "inspect_money",
}


@dataclass(frozen=True)
class RouterDecision:
    label: str
    tool: str | None
    confidence: float
    margin: float
    chat: bool
    needs_clarification: bool
    top: tuple[tuple[str, float], ...]


def normalize(raw: str) -> str:
    text = unicodedata.normalize("NFD", str(raw or "").lower().strip())
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    text = re.sub(r"[^a-z0-9% ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def features(raw: str) -> list[str]:
    text = normalize(raw)
    if not text:
        return []
    out = [f"w:{word}" for word in text.split(" ") if word]
    for size in (3, 4, 5):
        for index in range(0, max(0, len(text) - size + 1)):
            out.append(text[index : index + size])
    return out


class IntentRouter:
    """Loads the Android model and mirrors its scoring and thresholds."""

    def __init__(self, path: str | Path) -> None:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        self.classes: list[str] = [str(item) for item in payload["classes"]]
        self.vocab: dict[str, int] = {
            str(key): int(value) for key, value in payload["vocab"].items()
        }
        self.idf = np.asarray(payload["idf"], dtype=np.float32)
        self.coef = np.asarray(payload["coef"], dtype=np.float32)
        self.intercept = np.asarray(payload["intercept"], dtype=np.float32)

    def route(self, text: str) -> RouterDecision | None:
        counts: dict[str, int] = {}
        for feature in features(text):
            counts[feature] = counts.get(feature, 0) + 1
        if not counts:
            return None

        indices: list[int] = []
        values: list[float] = []
        norm_sq = 0.0
        for feature, count in counts.items():
            index = self.vocab.get(feature)
            if index is None:
                continue
            value = count * float(self.idf[index])
            indices.append(index)
            values.append(value)
            norm_sq += value * value
        if not indices or norm_sq <= 0.0:
            return None

        norm = math.sqrt(norm_sq)
        vector = np.asarray(values, dtype=np.float32) / norm
        logits = self.coef[:, indices] @ vector + self.intercept
        probs = _softmax(logits)
        order = np.argsort(-probs)[:3]
        top = tuple((self.classes[index], float(probs[index])) for index in order)
        label, confidence = top[0]
        second = top[1][1] if len(top) > 1 else 0.0
        margin = confidence - second
        tool = None if label in {"chat", "unknown"} else label
        threshold = 0.45 if tool in CRITICAL else 0.30
        needs_clarification = (
            tool is None or confidence < threshold or margin < 0.06
        )
        return RouterDecision(
            label=label,
            tool=tool,
            confidence=confidence,
            margin=margin,
            chat=label == "chat" and not needs_clarification,
            needs_clarification=needs_clarification,
            top=top,
        )


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - float(np.max(logits))
    exps = np.exp(shifted)
    total = float(np.sum(exps))
    return exps / total if total > 0 else np.zeros_like(exps)
