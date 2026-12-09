"""Local tools the LLM may consult instead of inventing an answer."""
from __future__ import annotations

from datetime import datetime

from .spanish_time import WEEKDAY_NAMES, clock_words, date_sentence, time_sentence


def system_time(now: datetime | None = None) -> dict:
    """Return the operating-system clock as a structured tool result.

    This is the only source of truth for time/date questions. It uses the
    server's local timezone, never the network or the browser clock.
    """
    value = now or datetime.now().astimezone()
    if value.tzinfo is None:
        value = value.astimezone()
    return {
        "name": "system_time",
        "iso": value.isoformat(),
        "epoch": value.timestamp(),
        "hour": value.hour,
        "minute": value.minute,
        "day": value.day,
        "month": value.month,
        "year": value.year,
        "weekday": WEEKDAY_NAMES[value.weekday()],
        "clock": clock_words(value),
        "spoken": time_sentence(value),
        "date_spoken": date_sentence(value),
        "timezone": str(value.tzinfo),
    }
