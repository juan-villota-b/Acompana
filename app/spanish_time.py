"""Spanish clock and calendar parsing for local reminders and time answers."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta

from .spanish_numbers import cardinal_to_words, parse_spanish_amount

WEEKDAYS = {
    "lunes": 0,
    "martes": 1,
    "miércoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sábado": 5,
    "domingo": 6,
}
MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
MONTH_NAMES = {value: key for key, value in MONTHS.items()}
WEEKDAY_NAMES = {value: key for key, value in WEEKDAYS.items()}


@dataclass(frozen=True)
class When:
    due: datetime
    matched: str
    day_explicit: bool = False
    start: int = 0
    end: int = 0


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower().strip())
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn")


WEEKDAYS_FOLD = {_fold(key): value for key, value in WEEKDAYS.items()}
MONTHS_FOLD = {_fold(key): value for key, value in MONTHS.items()}


def _number(token: str) -> int | None:
    token = token.strip()
    if not token:
        return None
    try:
        return parse_spanish_amount(token)
    except ValueError:
        return None


def _period_hour(hour: int, period: str | None) -> int:
    if period is None:
        return hour
    period = period.lower().strip(". ")
    if period in {"am", "a m", "a.m"}:
        return 0 if hour == 12 else hour
    if period in {"pm", "p m", "p.m"}:
        return hour + 12 if hour < 12 else hour
    if period == "manana":
        return hour
    if period == "tarde":
        return hour + 12 if hour < 12 else hour
    if period == "noche":
        if hour == 12:
            return 0
        return hour + 12 if hour < 12 else hour
    if period == "mediodia":
        return 12 if hour == 12 else (hour + 12 if hour < 12 else hour)
    if period == "medianoche":
        return 0
    return hour


def _clock_candidates(text: str) -> list[tuple[int, int, str, int, int]]:
    """Return (hour, minute, matched_text, start, end) for clock expressions."""
    folded = _fold(text)
    candidates: list[tuple[int, int, str, int, int]] = []

    colon = re.compile(
        r"(?<!\d)(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)?"
        r"(?:\s*(?:de\s+la\s+(manana|tarde|noche)|del\s+(mediodia)|de\s+la\s+(medianoche)))?"
    )
    for match in colon.finditer(folded):
        hour = int(match.group(1))
        minute = int(match.group(2))
        period = match.group(3) or match.group(4) or match.group(5) or match.group(6)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            hour = _period_hour(hour, period)
            candidates.append((hour, minute, match.group(0), match.start(), match.end()))

    words = re.compile(
        r"(?:\ba\s+)?\blas?\s+([a-záéíóúüñ]+|\d{1,2})"
        r"(?:\s+y\s+(media|cuarto|[a-záéíóúüñ]+|\d{1,2}))?"
        r"(?:\s+(de\s+la\s+(manana|tarde|noche)|del\s+(mediodia)|de\s+la\s+(medianoche)"
        r"|a\.?m\.?|p\.?m\.?))?"
    )
    for match in words.finditer(folded):
        hour = _number(match.group(1))
        if hour is None or not 0 <= hour <= 23:
            continue
        minute_token = match.group(2)
        minute = 0
        if minute_token:
            if minute_token == "media":
                minute = 30
            elif minute_token == "cuarto":
                minute = 15
            else:
                minute = _number(minute_token) or 0
        if not 0 <= minute <= 59:
            continue
        period = match.group(4) or match.group(5) or match.group(6)
        hour = _period_hour(hour, period)
        candidates.append((hour, minute, match.group(0), match.start(), match.end()))

    minus = re.compile(
        r"(?:\ba\s+)?\blas?\s+([a-záéíóúüñ]+|\d{1,2})\s+menos\s+(cuarto|[a-záéíóúüñ]+|\d{1,2})"
        r"(?:\s+(de\s+la\s+(manana|tarde|noche)|del\s+(mediodia)|a\.?m\.?|p\.?m\.?))?"
    )
    for match in minus.finditer(folded):
        hour = _number(match.group(1))
        if hour is None or not 0 <= hour <= 23:
            continue
        amount = 15 if match.group(2) == "cuarto" else _number(match.group(2))
        if amount is None or not 0 < amount < 60:
            continue
        minute = 60 - amount
        period = match.group(4) or match.group(5) or match.group(6)
        hour = _period_hour(hour, period)
        candidates.append((hour, minute, match.group(0), match.start(), match.end()))

    candidates.sort(key=lambda item: (":" in item[2], len(item[2])), reverse=True)
    return candidates


def _day_offset(text: str, now: datetime) -> tuple[datetime, bool] | None:
    folded = _fold(text)
    if re.search(r"\bpasado\s+manana\b", folded):
        base = now + timedelta(days=2)
        return base.replace(hour=0, minute=0, second=0, microsecond=0), True
    for match in re.finditer(r"\bmanana\b", folded):
        prefix = folded[max(0, match.start() - 7) : match.start()]
        if not prefix.endswith("de la "):
            base = now + timedelta(days=1)
            return base.replace(hour=0, minute=0, second=0, microsecond=0), True
    if re.search(r"\bhoy\b", folded):
        return now.replace(hour=0, minute=0, second=0, microsecond=0), True
    weekday = re.search(
        r"\b(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b",
        folded,
    )
    if weekday:
        target = WEEKDAYS_FOLD[weekday.group(1)]
        delta = (target - now.weekday()) % 7
        base = now + timedelta(days=delta)
        return base.replace(hour=0, minute=0, second=0, microsecond=0), True
    date = re.search(
        r"\b(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto"
        r"|septiembre|octubre|noviembre|diciembre)\b",
        folded,
    )
    if date:
        day, month = int(date.group(1)), MONTHS_FOLD[date.group(2)]
        year = now.year
        try:
            base = now.replace(year=year, month=month, day=day, hour=0, minute=0, second=0, microsecond=0)
        except ValueError:
            return None
        if base.date() < now.date():
            base = base.replace(year=year + 1)
        return base, True
    return None


def parse_when(text: str, now: datetime | None = None) -> When | None:
    """Parse 'a las 4 y media de la mañana', 'mañana a las 8', 'en 10 minutos'."""
    now = now or datetime.now().astimezone()
    folded = _fold(text)
    relative = re.search(
        r"\b(?:en|dentro\s+de|de)\s+([a-záéíóúüñ]+(?:\s+y\s+[a-záéíóúüñ]+)?|\d{1,3})"
        r"\s*(segundos?|minutos?|horas?|días?|dias?)\b",
        folded,
    )
    if relative:
        raw, unit = relative.group(1), relative.group(2)
        if raw in {"un", "una"}:
            quantity = 1
        elif raw in {"medio", "media"}:
            quantity = 0.5
        elif raw.isdigit():
            quantity = int(raw)
        else:
            quantity = _number(raw)
        if quantity is not None:
            factor = 1 if unit.startswith("segundo") else 60 if unit.startswith("minuto") else 3600
            if unit.startswith("d"):
                factor = 86400
            return When(
                now + timedelta(seconds=quantity * factor),
                relative.group(0),
                False,
                relative.start(),
                relative.end(),
            )

    clocks = _clock_candidates(text)
    if not clocks:
        return None
    hour, minute, matched, start, end = clocks[0]
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None

    day = _day_offset(text, now)
    if day:
        base, explicit = day
        due = base.replace(hour=hour, minute=minute)
    else:
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if due <= now + timedelta(seconds=30):
            due += timedelta(days=1)
        explicit = False
    return When(due, matched, explicit, start, end)


def clock_words(value: datetime) -> str:
    hour = value.hour
    minute = value.minute
    hour12 = hour % 12 or 12
    if hour == 12:
        period = "del mediodía"
    elif hour == 0:
        period = "de la medianoche"
    elif hour < 12:
        period = "de la mañana"
    elif hour < 19:
        period = "de la tarde"
    else:
        period = "de la noche"
    if minute == 0:
        minutes = "en punto"
    elif minute == 15:
        minutes = "y cuarto"
    elif minute == 30:
        minutes = "y media"
    else:
        minutes = f"y {cardinal_to_words(minute)}"
    article = "la" if hour12 == 1 else "las"
    hour_words = "una" if hour12 == 1 else cardinal_to_words(hour12)
    return f"{article} {hour_words} {minutes} {period}"


def time_sentence(value: datetime | None = None) -> str:
    value = value or datetime.now().astimezone()
    verb = "Es" if value.hour % 12 == 1 else "Son"
    return f"{verb} {clock_words(value)}."


def date_sentence(value: datetime | None = None) -> str:
    value = value or datetime.now().astimezone()
    return (
        f"Hoy es {WEEKDAY_NAMES[value.weekday()]}, {value.day} de "
        f"{MONTH_NAMES[value.month]} de {value.year}."
    )


def spoken_datetime(value: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now().astimezone()
    days = (value.date() - now.date()).days
    if days == 0:
        prefix = "hoy"
    elif days == 1:
        prefix = "mañana"
    elif days == 2:
        prefix = "pasado mañana"
    else:
        prefix = f"el {WEEKDAY_NAMES[value.weekday()]} {value.day} de {MONTH_NAMES[value.month]}"
    return f"{prefix} a {clock_words(value)}"


def duration_words(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    if seconds < 60:
        return "un segundo" if seconds == 1 else f"{cardinal_to_words(seconds)} segundos"
    minutes, rest = divmod(seconds, 60)
    if minutes < 60:
        text = "un minuto" if minutes == 1 else f"{cardinal_to_words(minutes)} minutos"
        if rest:
            text += f" y {cardinal_to_words(rest)} segundos"
        return text
    hours, minutes = divmod(minutes, 60)
    text = "una hora" if hours == 1 else f"{cardinal_to_words(hours)} horas"
    if minutes:
        text += f" y {cardinal_to_words(minutes)} minutos"
    return text


def until_sentence(target: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now().astimezone()
    if now.tzinfo is None:
        now = now.astimezone()
    if target.tzinfo is None:
        target = target.astimezone()
    if target <= now:
        target += timedelta(days=1)
    return f"Faltan {duration_words((target - now).total_seconds())} para {clock_words(target)}."
