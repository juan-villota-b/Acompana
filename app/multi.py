"""Split concatenated Spanish commands without breaking numbers or clocks."""
from __future__ import annotations

import re
import unicodedata

_PLACEHOLDER = " § "
_STRONG = re.compile(
    r"\s+(?:y\s+)?(?:luego|después\s+de\s+eso|despues\s+de\s+eso|después|despues|también|tambien)\s+",
    re.IGNORECASE,
)
_Y = re.compile(r"\s+y\s+", re.IGNORECASE)
_NUMBER_LEFT = (
    "treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|veinte|veintiuno|"
    "ciento|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|"
    "setecientos|ochocientos|novecientos"
)
_NUMBER_RIGHT = "uno|un|dos|tres|cuatro|cinco|seis|siete|ocho|nueve"
_CLOCK = (
    r"(?:una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|\d{1,2})"
)
_CLOCK_PART = r"(?:media|cuarto|diez|veinte|veinticinco|treinta|cuarenta|cincuenta)"
_CUES = {
    "qué", "que", "cuánto", "cuanto", "cuánta", "cuanta", "cómo", "como",
    "dónde", "donde", "dime", "diga", "pon", "ponme", "abre", "abrir",
    "cierra", "cerrar", "gasté", "gaste", "pagué", "pague", "compré", "compre",
    "recuérdame", "recuerdame", "avísame", "avisame", "prende", "apaga",
    "activa", "desactiva", "sube", "baja", "silencia", "anota", "registra",
    "suma", "resta", "multiplica", "divide", "vamos", "inicia", "termina",
    "agrega", "cuenta", "borra", "cancela", "muestra", "muéstrame", "muestrame",
    "llévame", "llevame", "ve a", "repite", "repítelo", "repitelo", "lista",
    "saldo", "total", "clima", "noticias", "batería", "bateria", "sistema",
    "linterna", "manos libres", "alarma", "recordatorio", "temporizador",
    "cambia", "mueve", "reprograma", "despiértame", "despiertame", "ayuda",
    "estado", "volumen", "silencio", "flash", "billete", "conteo", "billetera",
    "gasto", "gastos", "compra", "compras", "hora", "fecha", "día", "dia",
    "súbele", "subele", "bájale", "bajale", "repíteme", "repiteme", "apunta",
    "quita", "necesito", "listo", "lista", "disponible", "conectado", "cargando",
    "cargador", "resetea", "reinicia", "ya no", "sombrilla", "dame", "resultado",
    "sal", "oye", "vea", "mire", "disculpe", "quiero", "ir a", "limpia",
    "limpiar", "repetir", "terminó", "termino", "sigue", "seguir", "micrófono",
    "microfono", "subtotal", "resumen", "respuesta", "anterior", "hasta aquí",
    "hasta aqui", "suficiente", "no alcancé", "no alcance", "no escuché",
    "no escuche", "temperatura", "entra", "empieza", "ya cargó", "ya cargo",
    "cargó", "cargo", "operativo", "tengo", "alumbra", "mira", "llover",
    "visión", "vision", "funciona", "funcionando", "añade", "cuáles", "cuales",
    "nublado", "escucha", "permanente",
}


def fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", str(value or "").lower().strip())
    return re.sub(r"\s+", " ", "".join(c for c in decomposed if unicodedata.category(c) != "Mn"))


def split_commands(text: str) -> list[str]:
    trimmed = str(text or "").strip()
    if not trimmed:
        return []
    protected = _protect_times(_protect_numbers(trimmed))
    strong_parts = _STRONG.split(protected)
    if len(strong_parts) <= 1 and not _Y.search(protected):
        return [trimmed]
    clauses: list[str] = []
    for raw in strong_parts:
        part = raw.strip(" ,;.")
        if not part:
            continue
        y_parts = _Y.split(part)
        current = y_parts[0]
        for candidate_part in y_parts[1:]:
            candidate = f"{current} y {candidate_part}".strip()
            if _has_cue(current) and _has_cue(candidate_part):
                clauses.append(current.strip(" ,;."))
                current = candidate_part
            else:
                current = candidate
        clauses.append(current.strip(" ,;."))
    return [item.replace(_PLACEHOLDER, " y ").strip() for item in clauses if item.strip()]


def _protect_numbers(text: str) -> str:
    out = re.sub(
        rf"\b({_NUMBER_LEFT})\s+y\s+({_NUMBER_RIGHT})\b",
        rf"\1{_PLACEHOLDER}\2",
        text,
        flags=re.IGNORECASE,
    )
    out = re.sub(rf"\b(\d+)\s+y\s+(\d+)\b", rf"\1{_PLACEHOLDER}\2", out)
    out = re.sub(
        r"\b(\d+)\s+y\s+(un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|mil)\b",
        rf"\1{_PLACEHOLDER}\2",
        out,
        flags=re.IGNORECASE,
    )
    return out


def _protect_times(text: str) -> str:
    out = re.sub(
        rf"\b(a\s+las?\s+{_CLOCK})\s+y\s+({_CLOCK_PART})\b",
        rf"\1{_PLACEHOLDER}\2",
        text,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        rf"\b({_CLOCK}\s+(?:horas?|minutos?))\s+y\s+({_CLOCK_PART})\b",
        rf"\1{_PLACEHOLDER}\2",
        out,
        flags=re.IGNORECASE,
    )
    return out


def _has_cue(text: str) -> bool:
    folded = fold(text)
    if "por ciento" in folded:
        return True
    tokens = set(re.findall(r"[a-z0-9áéíóúüñ]+", folded))
    if tokens & _CUES:
        return True
    if re.search(r"\d", folded) and re.search(
        r"\d\s*(por(?!\s+favor)|entre|mas|más|menos)\b|\b(por(?!\s+favor)|entre|mas|más|menos)\s*\d",
        folded,
    ):
        return True
    return bool(re.fullmatch(r"[\d\s.,]+", folded))
