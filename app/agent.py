"""Local conversational agent with deterministic safety-critical tool routing."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

import httpx

from . import config
from .nlu.router import IntentRouter
from .spanish_numbers import parse_spanish_amount
from .spanish_time import parse_when, spoken_datetime

CHAT_PROMPT = """Eres Acompaña, el interlocutor principal de un asistente local para una persona con baja visión. Habla español colombiano claro, cálido y natural, en máximo dos frases y sin emojis. El sistema puede identificar siete denominaciones de billetes colombianos, contar efectivo, llevar la billetera, poner recordatorios y calcular; no afirmes que viste un billete ni inventes denominaciones, montos o resultados. No verifica autenticidad ni cuenta montones. Si el usuario quiere una acción visual que el enrutador no entendió, invítalo a pedirla con palabras sencillas. No incluyas notas, opciones, formato Markdown ni descripciones de mecanismos internos."""


SUPPORTED_BILLS_ANSWER = (
    "Reconozco billetes de mil, dos mil, cinco mil, diez mil, veinte mil, "
    "cincuenta mil y cien mil pesos."
)

COMMAND_HINT = (
    "Puedo identificar billetes, contar, llevar la billetera y los gastos, calcular, "
    "poner recordatorios, alarmas y temporizadores, y decirte la hora. "
    "Dime la orden con una hora o un monto, por ejemplo: recuérdame a las cuatro y media tomar agua."
)


@dataclass
class AgentDecision:
    action: str
    arguments: dict
    content: str = ""
    fallback: bool = False


class LocalAgent:
    def __init__(self, base_url=config.OLLAMA_BASE_URL) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(timeout=httpx.Timeout(30.0, connect=1.5))
        self._ping_ready = False
        self._ping_at = 0.0
        self.router: IntentRouter | None = None
        try:
            self.router = IntentRouter(config.INTENT_MODEL)
        except (OSError, ValueError, KeyError, TypeError):
            self.router = None

    def ping(self, max_age: float = 10.0) -> bool:
        """Report llama.cpp health, reusing the last result for `max_age` seconds."""
        if self._ping_at and time.monotonic() - self._ping_at < max_age:
            return self._ping_ready
        try:
            response = self.client.get(f"{self.base_url}/api/tags", timeout=1.0)
            self._ping_ready = response.status_code == 200
        except httpx.HTTPError:
            self._ping_ready = False
        self._ping_at = time.monotonic()
        return self._ping_ready

    def _chat(self, messages: list[dict], max_tokens: int = 100, temperature: float = 0.2) -> str:
        response = self.client.post(
            f"{self.base_url}/api/chat",
            json={
                "model": config.OLLAMA_MODEL,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_predict": max_tokens,
                    "top_k": 50,
                    "repeat_penalty": 1.05,
                },
            },
        )
        response.raise_for_status()
        return (response.json().get("message", {}).get("content") or "").strip()

    def phrase_time(self, text: str, tool_result: dict, scope: str = "time") -> str:
        """Ask the LLM to phrase a system_time tool result, with a safe fallback.

        The clock is read by the local tool, never by the model. The model only
        turns that result into a short sentence; if it is unavailable or drifts
        from the tool value, the deterministic tool sentence is returned.
        """
        fallback = (
            tool_result.get("date_spoken")
            if scope == "date"
            else tool_result.get("spoken")
        ) or tool_result.get("spoken") or ""
        clock = str(tool_result.get("clock") or "")
        hour = int(tool_result.get("hour") or 0)
        day = int(tool_result.get("day") or 0)
        weekday = str(tool_result.get("weekday") or "").lower()
        messages = [
            {
                "role": "system",
                "content": (
                    "Eres Acompaña, un asistente local para una persona con baja visión. "
                    "La herramienta system_time ya consultó el reloj del sistema. "
                    "Usa exclusivamente ese resultado; no inventes ni cambies la hora. "
                    "Responde en una sola frase corta, en español, sin Markdown."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Pregunta: {text}\n"
                    f"Resultado de system_time: {fallback}\n"
                    f"ISO: {tool_result.get('iso', '')}\n"
                    "Responde al usuario usando ese resultado."
                ),
            },
        ]
        try:
            content = self._chat(messages, max_tokens=60, temperature=0.1)
            if content:
                low = content.lower()
                if scope == "date":
                    if str(day) in content or (weekday and weekday in low):
                        return content
                else:
                    hour_word = clock.split()[0].lower() if clock else ""
                    if (
                        str(hour) in content
                        or str(hour % 12) in content
                        or (hour_word and hour_word in low)
                    ):
                        return content
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
            pass
        return fallback

    _COUNT_CONTINUE_RE = re.compile(
        r"\b(sigue|seguir|contin[uú]a|continuar|no\s+termines|no\s+terminar"
        r"|todav[íi]a\s+no|espera|esper[ae]|un\s+momento|otro\s+billete"
        r"|siguiente\s+billete|cuenta\s+este|cuenta\s+el)\b",
        re.IGNORECASE,
    )
    _COUNT_STOP_RE = re.compile(
        r"\b(termin\w*|finaliz\w*|acab\w*|suficiente|basta"
        r"|deja\s+de\s+contar|deje\s+de\s+contar|hasta\s+aqu[íi]"
        r"|cierra\s+el\s+conteo|cerrar\s+el\s+conteo|fin\s+del\s+conteo)\b"
        r"|^\s*(ya\s+est[áa]|listo|fin|silencio|ya)\s*[.!]*\s*$",
        re.IGNORECASE,
    )
    _COUNT_STOP_HINT_RE = re.compile(
        r"\b(termin\w*|finaliz\w*|acab\w*|listo|suficiente|basta|ya|fin"
        r"|deja|deje|parar|detener|cierra|cerrar|corta)\b",
        re.IGNORECASE,
    )
    _COUNT_BILL_RE = re.compile(
        r"\b(billete|billetes|plata|denominaci[oó]n|cu[aá]nto|qu[eé])\b",
        re.IGNORECASE,
    )
    _COUNT_QUESTION_RE = re.compile(
        r"^\s*(cu[aá]ndo|cu[aá]nto|qu[eé]|c[oó]mo|d[oó]nde|por\s+qu[eé]|qui[eé]n)\b"
        r"|\?\s*$",
        re.IGNORECASE,
    )

    @classmethod
    def classify_count_intent(cls, text: str) -> str | None:
        """Resolve clear count stop/continue phrases before asking the LLM.

        The small local model is unreliable on short negations such as
        "sigue contando" or "no termines". Clear phrases are resolved here;
        only phrases with a weak stop hint and no clear meaning reach
        :meth:`should_stop_counting`.
        """
        folded = str(text or "").strip()
        if not folded or cls._COUNT_QUESTION_RE.search(folded):
            return None
        if cls._COUNT_CONTINUE_RE.search(folded):
            return "continue"
        if cls._COUNT_STOP_RE.search(folded):
            return "stop"
        return None

    @classmethod
    def is_count_question(cls, text: str) -> bool:
        return bool(cls._COUNT_QUESTION_RE.search(str(text or "")))

    @classmethod
    def needs_count_classifier(cls, text: str) -> bool:
        """Use the LLM only for weak stop hints that are not bill questions."""
        folded = str(text or "")
        if cls._COUNT_QUESTION_RE.search(folded) or cls._COUNT_BILL_RE.search(folded):
            return False
        return bool(cls._COUNT_STOP_HINT_RE.search(folded))

    def should_stop_counting(self, text: str, count: int = 0, total: int = 0) -> bool | None:
        """Ask the LLM whether a count-related phrase means "finish counting".

        Returns True/False when the model answers clearly, or None when it is
        unavailable/ambiguous so the deterministic router can decide.
        """
        messages = [
            {
                "role": "system",
                "content": (
                    "Eres un clasificador de intención para Acompaña, un asistente local "
                    "de conteo de billetes. El usuario está en modo conteo. Decide si su "
                    "frase pide TERMINAR el conteo ahora. Responde SOLO con SI o NO.\n"
                    "SI significa terminar, finalizar o cerrar el conteo: "
                    "\"termina de contar\", \"termine el conteo\", \"ya está\", "
                    "\"suficiente\", \"deja de contar\", \"finaliza\".\n"
                    "NO significa cualquier otra cosa: contar otro billete, contar el "
                    "billete actual, preguntar cuánto lleva, preguntar qué billete es, "
                    "seguir contando, o hablar de otro tema.\n"
                    "Ejemplos:\n"
                    "Frase: termina de contar -> SI\n"
                    "Frase: ya está, suficiente -> SI\n"
                    "Frase: cuenta este billete -> NO\n"
                    "Frase: cuánto llevo -> NO\n"
                    "Frase: sigue contando -> NO\n"
                    "Frase: este billete es de veinte mil -> NO"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Frase: {text}\n"
                    f"Conteo actual: {count} billetes, total {total} pesos.\n"
                    "¿Quiere terminar el conteo? Responde SI o NO."
                ),
            },
        ]
        try:
            content = self._chat(messages, max_tokens=4, temperature=0.0).lower()
            if content.startswith("si") or content.startswith("sí"):
                return True
            if content.startswith("no"):
                return False
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
            pass
        return None

    @staticmethod
    def _expected_amount(text: str) -> str:
        """Extract the longest complete amount phrase without accepting partial parses."""
        from .spanish_numbers import parse_spanish_amount

        tokens = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9.]+", text)
        best = ""
        best_value = 0
        for start in range(len(tokens)):
            for end in range(start + 1, min(len(tokens), start + 9) + 1):
                candidate = " ".join(tokens[start:end])
                try:
                    value = parse_spanish_amount(candidate)
                except ValueError:
                    continue
                if value >= 1_000 and end - start >= best_value:
                    best = candidate
                    best_value = end - start
        return best

    @classmethod
    def _amount_spans(cls, text: str) -> list[dict]:
        """Locate amount phrases with their character spans, merging 'N de M'."""
        from .spanish_numbers import parse_spanish_amount

        tokens = [
            (match.group(0), match.start(), match.end())
            for match in re.finditer(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+|\d[\d.]*", text)
        ]
        spans: list[dict] = []
        index = 0
        while index < len(tokens):
            token = tokens[index][0]
            if (
                re.fullmatch(r"\d{1,3}(?:\.\d{3})*", token)
                and index + 1 < len(tokens)
                and tokens[index + 1][0] in {"mil", "millon", "millones"}
            ):
                scale = 1_000 if tokens[index + 1][0] == "mil" else 1_000_000
                value = int(token.replace(".", "")) * scale
                spans.append(
                    {
                        "value": value,
                        "start": tokens[index][1],
                        "end": tokens[index + 1][2],
                        "text": text[tokens[index][1] : tokens[index + 1][2]],
                    }
                )
                index += 2
                continue
            best = None
            for end in range(len(tokens), index, -1):
                phrase = text[tokens[index][1] : tokens[end - 1][2]]
                try:
                    value = parse_spanish_amount(phrase)
                except ValueError:
                    continue
                if value >= 1:
                    best = (end, value, tokens[index][1], tokens[end - 1][2], phrase)
                    break
            if best:
                spans.append(
                    {"value": best[1], "start": best[2], "end": best[3], "text": best[4]}
                )
                index = best[0]
            else:
                index += 1

        merged: list[dict] = []
        index = 0
        while index < len(spans):
            current = spans[index]
            if index + 1 < len(spans) and 1 <= current["value"] <= 20:
                between = text[current["end"] : spans[index + 1]["start"]]
                if re.fullmatch(r"\s*(?:billetes?\s+)?de\s*", between):
                    merged.append(
                        {
                            "value": current["value"] * spans[index + 1]["value"],
                            "start": current["start"],
                            "end": spans[index + 1]["end"],
                            "text": text[current["start"] : spans[index + 1]["end"]],
                        }
                    )
                    index += 2
                    continue
            merged.append(current)
            index += 1
        return merged

    @classmethod
    def _amounts(cls, text: str, minimum: int = 1_000) -> list[int]:
        return [
            span["value"]
            for span in cls._amount_spans(text)
            if span["value"] >= minimum
        ]

    @classmethod
    def _first_number(cls, text: str) -> int | None:
        spans = cls._amount_spans(text)
        if spans:
            return spans[0]["value"]
        try:
            from .spanish_numbers import parse_spanish_amount

            return parse_spanish_amount(text)
        except ValueError:
            return None

    @staticmethod
    def _reminder_delay(text: str) -> int | None:
        from .spanish_numbers import parse_spanish_amount

        match = re.search(
            r"\ben\s+([a-záéíóúüñ]+(?:\s+y\s+[a-záéíóúüñ]+)?|\d{1,3})"
            r"\s*(segundos?|minutos?|horas?)\b",
            text.lower(),
        )
        if not match:
            return None
        raw, unit = match.group(1).strip(), match.group(2)
        if raw in {"un", "una"}:
            quantity = 1
        elif raw in {"medio", "media"}:
            quantity = 0.5
        elif raw.isdigit():
            quantity = int(raw)
        else:
            try:
                quantity = parse_spanish_amount(raw)
            except ValueError:
                return None
        factor = 1 if unit.startswith("segundo") else 60 if unit.startswith("minuto") else 3_600
        return max(1, int(quantity * factor))

    @classmethod
    def _change_amounts(cls, text: str) -> tuple[int | None, int | None]:
        spans = cls._amount_spans(text)
        if len(spans) >= 2 and spans[0]["value"] < 1_000 and spans[1]["value"] < 1_000:
            # In everyday Colombian speech "pagué con 50" means 50.000.
            spans = [{**span, "value": span["value"] * 1_000} for span in spans]
        if len(spans) >= 2:
            # Mixed speech: "cincuenta mil ... treinta y dos" -> 32.000.
            if spans[0]["value"] < 1_000 <= spans[1]["value"]:
                spans[0] = {**spans[0], "value": spans[0]["value"] * 1_000}
            elif spans[1]["value"] < 1_000 <= spans[0]["value"]:
                spans[1] = {**spans[1], "value": spans[1]["value"] * 1_000}
        amounts = [span for span in spans if span["value"] >= 1_000]
        if len(amounts) < 2:
            return (amounts[0]["value"] if amounts else None), None
        paid_at = re.search(r"\b(pagu|pago|pagar|pare|par[oó])", text, re.IGNORECASE)
        price_at = re.search(r"\b(vale|bale|iba|cuesta|precio)\b", text, re.IGNORECASE)
        paid = next(
            (span["value"] for span in amounts if paid_at and span["start"] > paid_at.start()),
            None,
        )
        price = next(
            (span["value"] for span in amounts if price_at and span["start"] > price_at.start()),
            None,
        )
        if paid and price and paid != price:
            return paid, price
        if paid and not price and len(amounts) >= 2:
            after = [span for span in amounts if span["start"] > paid_at.start()]
            return after[0]["value"], after[1]["value"]
        if price_at and not paid_at and len(amounts) >= 2:
            return amounts[1]["value"], amounts[0]["value"]
        return amounts[0]["value"], amounts[1]["value"]

    @staticmethod
    def _reminder_text(text: str, when=None, default: str = "Recordatorio") -> str:
        cleaned = text
        if when is not None and when.end > when.start:
            cleaned = cleaned[: when.start] + " " + cleaned[when.end :]
        cleaned = re.sub(r"\brecu[eé]rdame\b", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(
            r"\b(recu[eé]rdame|configura(r)?|programa(r)?|agenda(r)?|crea(r)?|agrega(r)?"
            r"|anota(r)?|pon(er)?|tengo|que|para|un|una|este|esta|estos|estas"
            r"|recordatorio|recordatorios|alarma|alarmas|temporizador)\b",
            " ",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(
            r"\b(pasado\s+mañana|mañana|hoy|de\s+la\s+mañana|de\s+la\s+tarde|de\s+la\s+noche"
            r"|del\s+mediodía|de\s+la\s+medianoche|a\s+las?|en)\b",
            " ",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,;:¿?¡!")
        return cleaned or default

    @staticmethod
    def _reminder_kind(text: str) -> str:
        folded = text.lower()
        if "alarma" in folded:
            return "alarma"
        if "temporizador" in folded:
            return "temporizador"
        return "recordatorio"

    @staticmethod
    def _expense_concept(text: str) -> str:
        match = re.search(r"\ben\s+([^.;]+)$", text, re.IGNORECASE)
        if not match:
            match = re.search(r"\bpara\s+([^.;]+)$", text, re.IGNORECASE)
        return match.group(1).strip(" .,;:¿?¡!") if match else "gasto"

    @classmethod
    def _command_route(cls, text: str) -> AgentDecision | None:
        folded = text.lower().strip()
        if re.search(r"\b(repet|repite|repetir|otra vez|de nuevo)\b", folded):
            return AgentDecision("repeat_last", {})
        if re.search(
            r"\b(empieza|empezar|inicia|iniciar|activa|activar|modo)\b[^.?!]*\b(contar|conteo)\b"
            r"|\bcontar\s+billetes\b|\bcuenta\s+billetes\b",
            folded,
        ):
            return AgentDecision("count_start", {})
        if re.search(
            r"\b(cuenta|contar|suma|sumar|anota|anotar)\b[^.?!]*"
            r"\b(este\s+billete|esta\s+plata|el\s+billete|billete\s+actual|el\s+que\s+tengo)\b",
            folded,
        ):
            return AgentDecision("count_add", {})
        if re.search(
            r"\b(termina|terminar|para|parar|det[eé]n|detener|salir|finaliza|finalizar)\b"
            r"[^.?!]*\b(contar|conteo)\b",
            folded,
        ):
            return AgentDecision("count_stop", {})
        if re.search(
            r"\b(abre|abrir|enciende|encender|prende|prender|inicia|iniciar)\b"
            r"[^.?!]*\bc[aá]mara\b",
            folded,
        ):
            return AgentDecision("camera_start", {})
        if re.search(
            r"\b(apaga|apagar|det[eé]n|detener|cierra|cerrar|para|parar)\b"
            r"[^.?!]*\bc[aá]mara\b",
            folded,
        ):
            return AgentDecision("camera_stop", {})
        if re.search(
            r"\b(activa|activar|modo|enciende|encender)\b[^.?!]*\bmanos\s+libres\b",
            folded,
        ):
            return AgentDecision("hands_free_start", {})
        if re.search(
            r"\b(desactiva|desactivar|apaga|apagar|termina|terminar|det[eé]n|detener)\b"
            r"[^.?!]*\bmanos\s+libres\b",
            folded,
        ):
            return AgentDecision("hands_free_stop", {})
        if re.search(
            r"\b(det[eé]n|detener|calla|c[aá]llate|silencio|para de hablar|para el audio)\b",
            folded,
        ):
            return AgentDecision("stop_audio", {})
        # Navigation and configuration: a blind user can drive the whole page
        # with voice, without hunting for a tab or a slider.
        if re.search(
            r"\b(abre|abrir|muestra|mostrar|ve a|ir a|lleva a|vamos a)\b"
            r"[^.?!]*\b(chats|historial|conversaciones)\b",
            folded,
        ):
            return AgentDecision("view_chats", {})
        if re.search(
            r"\b(abre|abrir|muestra|mostrar|ve a|ir a|lleva a|vamos a)\b"
            r"[^.?!]*\b(m[eé]tricas|estad[ií]sticas|evaluaci[oó]n|rendimiento)\b",
            folded,
        ):
            return AgentDecision("view_metrics", {})
        if re.search(
            r"\b(abre|abrir|muestra|mostrar|ve a|ir a|lleva a|vamos a)\b"
            r"[^.?!]*\b(ajustes|configuraci[oó]n|opciones|preferencias)\b",
            folded,
        ):
            return AgentDecision("view_settings", {})
        if re.search(
            r"\b(abre|abrir|muestra|mostrar|ve a|ir a|lleva a|vamos a)\b"
            r"[^.?!]*\b(ayuda|instrucciones)\b",
            folded,
        ):
            return AgentDecision("view_help", {})
        if re.search(
            r"\b(vuelve|volver|regresa|regresar|ir|ve)\b[^.?!]*\b(inicio|principal|ahora|casa)\b"
            r"|^\s*(inicio|principal)\s*$",
            folded,
        ):
            return AgentDecision("view_now", {})
        if re.search(
            r"\b(lee|leer|describe|describir|qu[eé] hay en|qu[eé] se ve en)\b"
            r"[^.?!]*\b(pantalla|p[aá]gina)\b",
            folded,
        ):
            return AgentDecision("read_view", {})
        if re.search(
            r"\b(estado|diagn[oó]stico)\b[^.?!]*\b(sistema|modelos|equipo|servicios|todo)\b"
            r"|\b(qu[eé]|cu[aá]les)\s+modelos\b[^.?!]*\b(listos|disponibles|cargados|funcionan|tienes)\b",
            folded,
        ):
            return AgentDecision("system_status", {})
        if re.search(
            r"\b([uú]ltimo|ultima|[uú]ltima)\b[^.?!]*\b(chat|respuesta|conversaci[oó]n|llamada)\b",
            folded,
        ):
            return AgentDecision("chat_last", {})
        if re.search(r"\bautodiagn[oó]stico\b", folded):
            return AgentDecision("self_test", {})
        if re.search(
            r"\b(autodiagn[oó]stico|autodiagnostico|prueba|probar|verifica|verificar"
            r"|comprueba|comprobar)\b[^.?!]*\b(sistema|todo|modelos|servicios|funciona)\b",
            folded,
        ):
            return AgentDecision("self_test", {})
        if re.search(
            r"\b(abre|abrir|muestra|mostrar|repite|repetir)\b[^.?!]*\b(gu[ií]a|tutorial|onboarding)\b",
            folded,
        ):
            return AgentDecision("open_onboarding", {})
        if re.search(r"\b(umbral|confianza)\b", folded):
            if re.search(r"\b(sube|subir|aumenta|aumentar|incrementa|incrementar)\b", folded):
                return AgentDecision("threshold_delta", {"delta": 0.05})
            if re.search(r"\b(baja|bajar|disminuye|disminuir|reduce|reducir)\b", folded):
                return AgentDecision("threshold_delta", {"delta": -0.05})
            match = re.search(
                r"(?:umbral|confianza)[^.?!]*?\b(?:en|a)\s+"
                r"(\d{1,3}|[a-záéíóúüñ]+(?:\s+y\s+[a-záéíóúüñ]+)?)\s*(?:por\s*ciento|%)?",
                text,
                re.IGNORECASE,
            )
            if match is None:
                match = re.search(
                    r"(?:umbral|confianza)\s+"
                    r"(\d{1,3}|[a-záéíóúüñ]+(?:\s+y\s+[a-záéíóúüñ]+)?)\s*(?:por\s*ciento|%)?",
                    text,
                    re.IGNORECASE,
                )
            if match:
                try:
                    value = parse_spanish_amount(match.group(1))
                except ValueError:
                    value = None
                if value is not None and 50 <= value <= 99:
                    return AgentDecision("threshold_set", {"value": value})
        if re.search(
            r"\b(activa|activar|enciende|encender|habilita|habilitar)\b"
            r"[^.?!]*\b(anuncios|avisos)\b",
            folded,
        ):
            return AgentDecision("announce_on", {})
        if re.search(
            r"\b(desactiva|desactivar|apaga|apagar|silencia|silenciar)\b"
            r"[^.?!]*\b(anuncios|avisos)\b",
            folded,
        ):
            return AgentDecision("announce_off", {})
        if re.search(
            r"\b(activa|activar|enciende|encender)\b[^.?!]*\b(voz)\b"
            r"[^.?!]*\b(interfaz|men[uú]s|p[aá]gina|aplicaci[oó]n)\b",
            folded,
        ):
            return AgentDecision("interface_voice_on", {})
        if re.search(
            r"\b(desactiva|desactivar|apaga|apagar|silencia|silenciar)\b[^.?!]*\b(voz)\b"
            r"[^.?!]*\b(interfaz|men[uú]s|p[aá]gina|aplicaci[oó]n)\b",
            folded,
        ):
            return AgentDecision("interface_voice_off", {})
        if re.search(r"\b(modo\s+bajo\s+consumo|ahorra(r)?\s+bater[ií]a)\b", folded):
            if re.search(r"\b(desactiva|desactivar|apaga|apagar|quita|quitar)\b", folded):
                return AgentDecision("low_power_off", {})
            return AgentDecision("low_power_on", {})
        if re.search(
            r"\b(recuerda|recordar|mant[eé]n|mantener)\b[^.?!]*\b(contexto|conversaci[oó]n)\b",
            folded,
        ):
            return AgentDecision("context_on", {})
        if re.search(
            r"\b(olvida|olvidar|no recuerdes|sin contexto)\b[^.?!]*\b(contexto|conversaci[oó]n)?\b",
            folded,
        ):
            return AgentDecision("context_off", {})
        if (
            re.search(
                r"\b(texto|letra)\b[^.?!]*\b(m[aá]s\s+grande|grande|aumenta|agranda)\b",
                folded,
            )
            or re.search(r"\b(aumenta|agranda)\b[^.?!]*\b(texto|letra)\b", folded)
        ) and not re.search(r"\b(lee|leer|dice|documento|r[oó]tulo|rotulo|transcribe)\b", folded):
            return AgentDecision("text_large", {})
        if (
            re.search(
                r"\b(texto|letra)\b[^.?!]*\b(m[aá]s\s+peque[nñ]o|normal|reduce|disminuye)\b",
                folded,
            )
            or re.search(r"\b(reduce|disminuye)\b[^.?!]*\b(texto|letra)\b", folded)
        ) and not re.search(r"\b(lee|leer|dice|documento|r[oó]tulo|rotulo|transcribe)\b", folded):
            return AgentDecision("text_normal", {})
        if re.search(r"\b(tema|modo)\b[^.?!]*\b(claro|d[ií]a)\b", folded):
            return AgentDecision("theme_light", {})
        if re.search(r"\b(tema|modo)\b[^.?!]*\b(oscuro|noche)\b", folded):
            return AgentDecision("theme_dark", {})
        if re.search(
            r"\b(qu[eé] me dijiste|que me dijiste|qu[eé] me respondiste|que me respondiste"
            r"|[uú]ltima respuesta|ultima respuesta|resumen de la conversaci[oó]n"
            r"|en qu[eé] quedamos|qu[eé] est[aá]bamos hablando)\b",
            folded,
        ):
            field = "last_answer"
            if re.search(r"\b(resumen|hablando|quedamos)\b", folded):
                field = "summary"
            return AgentDecision("memory", {"field": field})

        if re.search(
            r"\b(cu[aá]nto me queda|cu[aá]nto hay en la billetera|cu[aá]nta plata me queda"
            r"|saldo de la billetera|resumen de la billetera|estado de la billetera)\b",
            folded,
        ):
            return AgentDecision("wallet_summary", {})
        if re.search(r"\b(historial|movimientos|c[oó]mo abr[ií]|[uú]ltima apertura)\b[^.?!]*\b(billetera|caja)\b", folded):
            return AgentDecision("wallet_history", {})
        if re.search(r"\b(reinicia|reiniciar|borra|borrar|limpia|limpiar|cierra|cerrar)\b[^.?!]*\b(billetera|caja)\b", folded):
            return AgentDecision("wallet_reset", {})
        if re.search(
            r"\b(agrega|agregar|a[ñn]ade|a[ñn]adir|suma|sumar|pon|poner)\b[^.?!]*\b(billetera|caja)\b",
            folded,
        ):
            amounts = cls._amounts(text, 1)
            if amounts:
                return AgentDecision("wallet_add", {"amount": amounts[0]})
            return AgentDecision(
                "none", {}, "Dime cuánto agregas a la billetera. Por ejemplo: agrega cincuenta mil."
            )
        if re.search(
            r"\b(empec[eé]|empezar|abre|abrir|inicia|iniciar|tengo|traigo|cargo)\b[^.?!]*\b(billetera|efectivo|bolsillo|caja|d[ií]a)\b",
            folded,
        ):
            amounts = cls._amounts(text, 1)
            if amounts:
                return AgentDecision("wallet_open", {"cash": amounts[0]})
            if re.search(r"\b(conteo|contado|contados)\b", folded):
                return AgentDecision("wallet_open", {"from_count": True})
            return AgentDecision("none", {}, "Dime con cuánto efectivo empiezas. Por ejemplo: empecé el día con cien mil pesos.")

        if re.search(r"\bclima\b|\btemperatura\b", folded):
            match = re.search(r"\ben\s+([a-záéíóúüñ ]{3,30})$", text, re.IGNORECASE)
            return AgentDecision("weather", {"city": match.group(1).strip() if match else ""})
        if re.search(r"\bnoticias?\b", folded):
            match = re.search(r"\b(una|un|dos|tres|cuatro|cinco|\d)\b", folded)
            count = 1
            if match:
                token = match.group(1)
                count = {"una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}.get(token, 1)
                if token.isdigit():
                    count = max(1, min(5, int(token)))
            topic = "deportes" if "deporte" in folded else "tecnología" if "tecnolog" in folded else ""
            return AgentDecision("news", {"count": count, "topic": topic})

        if re.search(r"\b(cu[aá]nto llevo gastado)\b", folded):
            return AgentDecision("expense_total", {})
        if re.search(
            r"\b(cu[aá]nto llevo|cu[aá]ntos? (billetes )?(llevo|tengo)|cu[aá]nto es el total"
            r"|total (del|de el) conteo|dame el total|qu[eé] total)\b",
            folded,
        ):
            return AgentDecision("count_total", {})
        if re.search(
            r"\b(cambia|cambiar|mueve|mover|reprograma|reprogramar|corrige|corregir)\b", folded
        ) and re.search(r"\b(recordatorio|recordatorios|alarma|alarmas|temporizador)\b", folded):
            when = parse_when(text)
            if when is not None:
                base = text[: when.start] + " " + text[when.end :]
                query = re.sub(
                    r"\b(cambia(r)?|mueve(r)?|reprograma(r)?|corrige|corregir|el|la|los|las|mi|mis"
                    r"|recordatorio|recordatorios|alarma|alarmas|temporizador|a|para|hasta"
                    r"|mañana|hoy|pasado)\b",
                    " ",
                    base,
                    flags=re.IGNORECASE,
                )
                query = re.sub(r"^\s*(de|del|la|el|los|las)\s+", "", query.strip(), flags=re.IGNORECASE)
                return AgentDecision(
                    "reminder_reschedule",
                    {
                        "due_at": when.due.timestamp(),
                        "query": query.strip(" .,;:¿?¡!"),
                        "kind": cls._reminder_kind(text),
                    },
                )
            return AgentDecision(
                "none",
                {},
                "Dime la nueva hora. Por ejemplo: cambia el recordatorio de tomar agua a las cinco de la tarde.",
            )
        if re.search(
            r"\b(cancela|cancelar|borra|borrar|elimina|eliminar|quita|quitar)\b",
            folded,
        ) and re.search(r"\b(recordatorio|recordatorios|alarma|alarmas|temporizador)\b", folded):
            if re.search(
                r"\b(cancela|cancelar|borra|borrar|elimina|eliminar|quita|quitar)\s+"
                r"(los|las|todos|todas)\s+(recordatorios|alarmas)\b",
                folded,
            ):
                return AgentDecision("reminder_clear", {})
            if re.search(r"\b([uú]ltimo|ultima|[uú]ltima)\b", folded):
                return AgentDecision("reminder_cancel_last", {})
            query = re.sub(
                r"\b(cancela(r)?|borra(r)?|elimina(r)?|quita(r)?|el|la|los|las|mi|mis"
                r"|recordatorio|recordatorios|alarma|alarmas|temporizador)\b",
                " ",
                text,
                flags=re.IGNORECASE,
            )
            query = re.sub(r"^\s*(de|del|la|el|los|las)\s+", "", query.strip(), flags=re.IGNORECASE)
            query = query.strip(" .,;:¿?¡!")
            if not query:
                return AgentDecision(
                    "reminder_cancel_last", {"kind": cls._reminder_kind(text)}
                )
            return AgentDecision("reminder_cancel", {"query": query})
        if re.search(
            r"\b(deshaz|deshacer|quita|quitar|borra|borrar|elimina|eliminar)\b"
            r"[^.?!]*\b([uú]ltimo|ultima|[uú]ltima)\b",
            folded,
        ):
            return AgentDecision("ledger_undo", {})
        if re.search(
            r"\b(reinicia|reiniciar|borra|borrar|limpia|limpiar|resetea|resetear)\b"
            r"[^.?!]*\b(conteo|cuenta)\b",
            folded,
        ):
            return AgentDecision("ledger_reset", {})
        if re.search(
            r"\b(cu[aá]nto (he |hab[aá]mos )?gastado|cu[aá]nto llevo gastado|cu[aá]nto gast[eé]"
            r"|total de gastos|gastos de hoy)\b",
            folded,
        ):
            return AgentDecision("expense_total", {})
        if re.search(
            r"\b(qu[eé] gastos|mis gastos|en qu[eé] he gastado|lista de gastos)\b",
            folded,
        ):
            return AgentDecision("expense_list", {})
        if re.search(r"\b(gast[eé]|gasto|anota|anotar|registra|registrar)\b", folded):
            amounts = cls._amounts(text, minimum=100)
            if amounts:
                return AgentDecision(
                    "expense_add",
                    {"amount": amounts[0], "concept": cls._expense_concept(text)},
                )
            if re.search(r"\b(gasto|gast[eé])\b", folded):
                return AgentDecision(
                    "none",
                    {},
                    "Dime cuánto gastaste y en qué. Por ejemplo: gasté veinte mil en taxi.",
                )
        if re.search(
            r"\b(recu[eé]rdame|recordatorio|recordatorios|alarma|alarmas|temporizador"
            r"|programa(r)?|agenda(r)?|configura(r)?)\b",
            folded,
        ) or re.search(r"\btengo\b[^.?!]*\ba\s+las?\b", folded) or re.search(
            r"\b(qu[eé] tengo pendiente|qu[eé] tengo para|mi agenda|mi d[ií]a"
            r"|cu[aá]ndo (es|tengo))\b",
            folded,
        ):
            if re.search(
                r"\b(qu[eé] recordatorios|mis recordatorios|recordatorios (tengo|pendientes)"
                r"|qu[eé] alarma|mis alarmas|alarmas (tengo|pendientes)"
                r"|qu[eé] tengo pendiente|qu[eé] tengo para|lista de recordatorios"
                r"|lista de alarmas|mi agenda|mi d[ií]a"
                r"|a qu[eé] hora (es|tengo) (el|la|mi|los|las)?\s*"
                r"(recordatorio|alarma|temporizador)"
                r"|cu[aá]ndo (es|tengo))\b",
                folded,
            ):
                return AgentDecision("reminder_list", {})
            if re.search(
                r"\b(cancela|cancelar|borra|borrar|elimina|eliminar)\s+"
                r"(los|las|todos|todas)?\s*(recordatorios|alarmas)\b",
                folded,
            ):
                return AgentDecision("reminder_clear", {})
            kind = cls._reminder_kind(text)
            when = parse_when(text)
            if when is not None:
                return AgentDecision(
                    "reminder_set",
                    {
                        "due_at": when.due.timestamp(),
                        "text": cls._reminder_text(text, when, default=kind.capitalize()),
                        "kind": kind,
                    },
                )
            return AgentDecision(
                "none",
                {},
                "Dime cuándo te lo recuerdo. Por ejemplo: recuérdame mañana a las cuatro y media de la mañana tomar agua.",
            )
        if re.search(
            r"\b(ayuda|qu[eé] puedes hacer|qu[eé] sabes hacer|comandos|capacidades"
            r"|para qu[eé] sirves)\b",
            folded,
        ):
            return AgentDecision("help", {})
        if re.search(
            r"\b(qu[eé] hora|a qu[eé] hora|hora es|qu[eé] d[ií]a|fecha de hoy|qu[eé] fecha)\b", folded
        ):
            scope = "date" if re.search(r"\b(d[ií]a|fecha)\b", folded) else "time"
            return AgentDecision("time", {"scope": scope})
        if re.search(
            r"\b(cu[aá]nto falta|cu[aá]nto tiempo falta|falta mucho)\b", folded
        ):
            when = parse_when(text)
            return AgentDecision(
                "time_until",
                {"due_at": when.due.timestamp() if when is not None else None},
            )
        percent = re.search(
            r"(\d{1,3}|[a-záéíóúüñ]+)\s*(?:por\s*ciento|%)\s*(?:de\s+)?(.+)",
            text,
            re.IGNORECASE,
        )
        if percent:
            rate = cls._first_number(percent.group(1))
            base = cls._first_number(percent.group(2))
            if rate is not None and base is not None:
                return AgentDecision("calc_percent", {"rate": rate, "base": base})
        fraction = re.search(r"\b(la\s+mitad|el\s+doble|el\s+triple)\s+de\s+(.+)", text, re.IGNORECASE)
        if fraction:
            base = cls._first_number(fraction.group(2))
            if base is not None:
                factor = 0.5 if "mitad" in fraction.group(1).lower() else 2 if "doble" in fraction.group(1).lower() else 3
                return AgentDecision("calc_math", {"left": base, "right": factor, "operator": "mul"})
        arithmetic = re.search(
            r"(.+?)\s+(por|entre|dividido\s+entre|multiplicado\s+por|menos)\s+(.+)",
            text,
            re.IGNORECASE,
        )
        if arithmetic and "por ciento" not in folded:
            left = cls._first_number(arithmetic.group(1))
            right = cls._first_number(arithmetic.group(3))
            if left is not None and right is not None:
                operator = {
                    "por": "mul",
                    "multiplicado por": "mul",
                    "entre": "div",
                    "dividido entre": "div",
                    "menos": "sub",
                }[arithmetic.group(2).lower()]
                if operator != "div" or right != 0:
                    return AgentDecision(
                        "calc_math",
                        {"left": left, "right": right, "operator": operator},
                    )
        if re.search(
            r"\b(pagu|pago|pagar|pare|par[oó])[^.?!]*\b(con|vale|bale|iba|va|cuesta|precio)\b"
            r"|\b(cu[aá]nto me devuelven|vuelto|cambio)\b",
            folded,
        ) or (
            len(cls._amount_spans(text)) >= 2
            and re.search(r"\b(pagu|pago|pagar|pare|par[oó]|vale|bale|iba|cuesta|precio)", folded)
        ):
            paid, price = cls._change_amounts(text)
            return AgentDecision("calc_change", {"paid": paid, "price": price})
        if re.search(
            r"\b(cu[aá]nto es|cu[aá]nto suman|suma|sumar|total de)\b", folded
        ) or ("más" in folded and len(cls._amounts(text)) >= 2):
            return AgentDecision("calc_sum", {"amounts": cls._amounts(text)})
        if re.search(
            r"\b(qu[eé]|cu[aá]les)\s+(billetes|denominaciones)\b"
            r"[^.?!]*(puedes|sabes|reconoce|reconoces|reconocer|detecta|detectas|detectar"
            r"|identifica|identificas|identificar|maneja|manejas|hay)\b",
            folded,
        ):
            return AgentDecision("none", {}, SUPPORTED_BILLS_ANSWER)
        if re.search(r"\b(billete|billetes|plata|dinero|denominaci[oó]n|pesos|cu[aá]nto vale|cu[aá]nta plata)\b", folded):
            return AgentDecision(
                "inspect_money", {"expected_amount_text": cls._expected_amount(text)}
            )
        return None

    @staticmethod
    def _unavailable() -> AgentDecision:
        return AgentDecision(
            "none",
            {},
            "Puedo identificar un billete, contar, llevar la billetera y poner recordatorios. La conversación no está disponible ahora.",
            fallback=True,
        )

    def decide(self, text: str, history: list[dict]) -> AgentDecision:
        command = self._command_route(text)
        if command is not None:
            return command

        if self.router is not None:
            routed = self.router.route(text)
            if routed is not None:
                if routed.tool and not routed.needs_clarification:
                    mapped = self._route_from_tool(routed.tool, text)
                    if mapped is not None:
                        return mapped
                if routed.label == "chat":
                    return self._chat_decision(text, history)
                if routed.needs_clarification:
                    return AgentDecision(
                        "none",
                        {},
                        "No entendí esa orden. Puedo ayudarte con la hora, recordatorios, "
                        "billetera, billetes, cálculos, clima o noticias.",
                    )

        if re.search(
            r"^\s*(pon|ponme|configura|programa|agenda|cambia|mueve|cancela|borra"
            r"|anota|registra|gast[eé]|abre|agrega)\b",
            text.lower(),
        ):
            return AgentDecision("none", {}, COMMAND_HINT)
        return self._chat_decision(text, history)

    def _route_from_tool(self, tool: str, text: str) -> AgentDecision | None:
        folded = text.lower().strip()
        if tool == "time_now":
            scope = "date" if re.search(r"\b(d[ií]a|fecha)\b", folded) else "time"
            return AgentDecision("time", {"scope": scope})
        if tool == "help":
            return AgentDecision("help", {})
        if tool == "repeat_last":
            return AgentDecision("repeat_last", {})
        if tool == "system_status":
            return AgentDecision("system_status", {})
        if tool == "weather":
            match = re.search(r"\ben\s+([a-záéíóúüñ ]{3,30})$", text, re.IGNORECASE)
            return AgentDecision("weather", {"city": match.group(1).strip() if match else ""})
        if tool == "news":
            match = re.search(r"\b(una|un|dos|tres|cuatro|cinco|\d)\b", folded)
            count = 1
            if match:
                token = match.group(1)
                count = {"una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}.get(token, 1)
                if token.isdigit():
                    count = max(1, min(5, int(token)))
            topic = "deportes" if "deporte" in folded else "tecnología" if "tecnolog" in folded else ""
            return AgentDecision("news", {"count": count, "topic": topic})
        if tool == "wallet_summary":
            return AgentDecision("wallet_summary", {})
        if tool == "wallet_reset":
            return AgentDecision("wallet_reset", {})
        if tool == "wallet_open":
            amounts = self._amounts(text, 1)
            if amounts:
                return AgentDecision("wallet_open", {"cash": amounts[0]})
            if re.search(r"\b(conteo|contado|contados)\b", folded):
                return AgentDecision("wallet_open", {"from_count": True})
            return AgentDecision("none", {}, "Dime con cuánto efectivo empiezas.")
        if tool == "expense_add":
            amounts = self._amounts(text, 1)
            if not amounts:
                return AgentDecision("none", {}, "Dime cuánto gastaste y en qué.")
            return AgentDecision(
                "expense_add",
                {"amount": amounts[0], "concept": self._expense_concept(text)},
            )
        if tool == "expense_total":
            return AgentDecision("expense_total", {})
        if tool == "expense_list":
            return AgentDecision("expense_list", {})
        if tool in {"reminder", "reminder_clock"}:
            when = parse_when(text)
            if when is None:
                return AgentDecision("none", {}, "Dime cuándo te lo recuerdo.")
            return AgentDecision(
                "reminder_set",
                {
                    "due_at": when.due.timestamp(),
                    "text": self._reminder_text(text, when, default=self._reminder_kind(text).capitalize()),
                    "kind": self._reminder_kind(text),
                },
            )
        if tool == "reminder_list":
            return AgentDecision("reminder_list", {})
        if tool == "reminder_cancel":
            return AgentDecision("reminder_cancel_last", {})
        if tool == "count_start":
            return AgentDecision("count_start", {})
        if tool == "count_add":
            return AgentDecision("count_add", {})
        if tool == "count_stop":
            return AgentDecision("count_stop", {})
        if tool == "count_total":
            return AgentDecision("count_total", {})
        if tool == "inspect_money":
            return AgentDecision("inspect_money", {"expected_amount_text": self._expected_amount(text)})
        if tool == "memory":
            field = "last_user"
            if re.search(r"\b(gast|compra|compr)", folded):
                field = "last_expense"
            elif re.search(r"\b(resumen|hablamos|quedamos|conversaci[oó]n)\b", folded):
                field = "summary"
            elif re.search(r"\b(respuesta|respondiste|dijiste)\b", folded):
                field = "last_answer"
            return AgentDecision("memory", {"field": field})
        if tool in {"torch", "hands_free", "volume_control", "battery_status"}:
            return AgentDecision(
                "none",
                {},
                "Ese control pertenece al teléfono; en la web usa los botones de la página.",
            )
        return None

    def _chat_decision(self, text: str, history: list[dict]) -> AgentDecision:
        messages = [{"role": "system", "content": CHAT_PROMPT}]
        messages.extend(history[-8:])
        messages.append({"role": "user", "content": text})
        try:
            content = self._chat(messages, max_tokens=100, temperature=0.2)
            if not content:
                raise ValueError("The agent returned an empty response")
            return AgentDecision("none", {}, content)
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            return self._unavailable()
