"""Deterministic Spanish cardinal parsing for Colombian pesos."""
from __future__ import annotations

import re
import unicodedata

_SMALL = {
    "cero": 0,
    "un": 1,
    "uno": 1,
    "una": 1,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
    "diez": 10,
    "once": 11,
    "doce": 12,
    "trece": 13,
    "catorce": 14,
    "quince": 15,
    "dieciseis": 16,
    "diecisiete": 17,
    "dieciocho": 18,
    "diecinueve": 19,
    "veinte": 20,
    "veintiun": 21,
    "veintiuno": 21,
    "veintiuna": 21,
    "veintidos": 22,
    "veintitres": 23,
    "veinticuatro": 24,
    "veinticinco": 25,
    "veintiseis": 26,
    "veintisiete": 27,
    "veintiocho": 28,
    "veintinueve": 29,
    "treinta": 30,
    "cuarenta": 40,
    "cincuenta": 50,
    "sesenta": 60,
    "setenta": 70,
    "ochenta": 80,
    "noventa": 90,
    "cien": 100,
    "ciento": 100,
    "doscientos": 200,
    "doscientas": 200,
    "trescientos": 300,
    "trescientas": 300,
    "cuatrocientos": 400,
    "cuatrocientas": 400,
    "quinientos": 500,
    "quinientas": 500,
    "seiscientos": 600,
    "seiscientas": 600,
    "setecientos": 700,
    "setecientas": 700,
    "ochocientos": 800,
    "ochocientas": 800,
    "novecientos": 900,
    "novecientas": 900,
}
_WORD_RE = re.compile(r"[^a-z0-9.]+", re.IGNORECASE)


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower().strip())
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn")


def parse_spanish_amount(text: str) -> int:
    """Parse a complete Spanish cardinal phrase, rejecting partial interpretations."""
    folded = _fold(text)
    folded = re.sub(r"\s+de\s+(?:pesos|cop|colombianos)\s*$", "", folded)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+|\d+", folded):
        return int(folded.replace(".", ""))
    tokens = [token for token in _WORD_RE.split(folded) if token]
    tokens = [token for token in tokens if token not in {"pesos", "cop", "colombianos"}]
    if not tokens:
        raise ValueError("Monto vacío")
    total = 0
    group = 0
    previous_scale = float("inf")
    expecting_number = True
    for token in tokens:
        if token == "y":
            if expecting_number:
                raise ValueError(f"Conjunción inesperada en {text!r}")
            expecting_number = True
            continue
        scale = 1
        if token in {"mil", "miles"}:
            scale = 1_000
            if group == 0:
                group = 1
        elif token in {"millon", "millones"}:
            scale = 1_000_000
            if token == "millon" and group == 0:
                group = 1
        if scale > 1:
            if scale >= previous_scale or group == 0:
                raise ValueError(f"Multiplicador inválido en {text!r}")
            total += group * scale
            group = 0
            previous_scale = scale
            expecting_number = False
            continue
        if token not in _SMALL:
            raise ValueError(f"Número desconocido {token!r} en {text!r}")
        group += _SMALL[token]
        expecting_number = False
    if expecting_number:
        raise ValueError(f"Número incompleto en {text!r}")
    return total + group


_UNITS = {
    0: "cero",
    1: "uno",
    2: "dos",
    3: "tres",
    4: "cuatro",
    5: "cinco",
    6: "seis",
    7: "siete",
    8: "ocho",
    9: "nueve",
    10: "diez",
    11: "once",
    12: "doce",
    13: "trece",
    14: "catorce",
    15: "quince",
    16: "dieciséis",
    17: "diecisiete",
    18: "dieciocho",
    19: "diecinueve",
}
_TENS = {
    20: "veinte",
    30: "treinta",
    40: "cuarenta",
    50: "cincuenta",
    60: "sesenta",
    70: "setenta",
    80: "ochenta",
    90: "noventa",
}
_TWENTIES = {
    21: "veintiuno",
    22: "veintidós",
    23: "veintitrés",
    24: "veinticuatro",
    25: "veinticinco",
    26: "veintiséis",
    27: "veintisiete",
    28: "veintiocho",
    29: "veintinueve",
}
_HUNDREDS = {
    100: "cien",
    200: "doscientos",
    300: "trescientos",
    400: "cuatrocientos",
    500: "quinientos",
    600: "seiscientos",
    700: "setecientos",
    800: "ochocientos",
    900: "novecientos",
}


def _apocopate(words: str) -> str:
    if words.endswith("veintiuno"):
        return words[: -len("veintiuno")] + "veintiún"
    if words.endswith("uno"):
        return words[: -len("uno")] + "un"
    return words


def _below_100(value: int) -> str:
    if value < 20:
        return _UNITS[value]
    if value in _TWENTIES:
        return _TWENTIES[value]
    tens, unit = divmod(value, 10)
    base = _TENS[tens * 10]
    return base if unit == 0 else f"{base} y {_UNITS[unit]}"


def _below_1000(value: int) -> str:
    if value < 100:
        return _below_100(value)
    hundreds, rest = divmod(value, 100)
    base = "ciento" if hundreds == 1 else _HUNDREDS[hundreds * 100]
    return base if rest == 0 else f"{base} {_below_100(rest)}"


def cardinal_to_words(value: int) -> str:
    """Spanish cardinal for 0..999.999.999, used for totals and change."""
    if value < 0:
        raise ValueError("El monto no puede ser negativo")
    if value < 1_000:
        return _below_1000(value)
    if value < 1_000_000:
        thousands, rest = divmod(value, 1_000)
        words = "mil" if thousands == 1 else f"{_apocopate(_below_1000(thousands))} mil"
        return words if rest == 0 else f"{words} {_below_1000(rest)}"
    if value < 1_000_000_000:
        millions, rest = divmod(value, 1_000_000)
        words = "un millón" if millions == 1 else f"{_apocopate(_below_1000(millions))} millones"
        return words if rest == 0 else f"{words} {cardinal_to_words(rest)}"
    raise ValueError("Monto demasiado grande")


def amount_to_words(value: int, include_currency: bool = True) -> str:
    """Natural spoken amount, e.g. 60000 -> 'sesenta mil pesos'."""
    words = cardinal_to_words(value)
    if not include_currency:
        return words
    if value == 1:
        return "un peso"
    if value and value % 1_000_000 == 0:
        return f"{words} de pesos"
    return f"{words} pesos"


def denomination_to_words(value: int, include_currency=True) -> str:
    phrases = {
        1_000: "mil",
        2_000: "dos mil",
        5_000: "cinco mil",
        10_000: "diez mil",
        20_000: "veinte mil",
        50_000: "cincuenta mil",
        100_000: "cien mil",
    }
    if value not in phrases:
        raise ValueError(f"Denominación no soportada: {value}")
    return f"{phrases[value]} pesos" if include_currency else phrases[value]
