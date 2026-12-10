"""FastAPI entry point for the fully local Acompaña MVP."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import subprocess
import time
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, diagnostics
from .agent import LocalAgent
from .chats import ChatStore
from .ledger import CountLedger, CountUpdate, ExpenseStore, ReminderStore
from .metrics import MetricsStore
from .multi import split_commands
from .online import NO_CONNECTION, news as online_news, weather as online_weather
from .selftest import run_self_test
from .settings import SettingsStore, settings_path
from .spanish_numbers import amount_to_words, cardinal_to_words, denomination_to_words, parse_spanish_amount
from .spanish_time import spoken_datetime, until_sentence
from .temporal import FrameState, TemporalAnnouncer
from .tools import system_time
from .two_stage import TwoStageDetector
from .vision import VisionError
from .wallet import WalletStore
from .voice import PiperService, VoskService

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("acompania")


class AgentRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2_000)
    history: list[dict] = Field(default_factory=list, max_length=12)
    chat_id: str | None = Field(default=None, max_length=40)
    source: str = Field(default="text", max_length=40)
    view: str = Field(default="now", max_length=40)


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=6_000)


class ChatCreateRequest(BaseModel):
    user_text: str = Field(min_length=1, max_length=8_000)
    answer: str = Field(min_length=1, max_length=8_000)
    action: str = Field(default="none", max_length=60)
    source: str = Field(default="system", max_length=40)
    status: str = Field(default="ok", max_length=20)
    meta: dict = Field(default_factory=dict)


class MetricsEventRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    data: dict = Field(default_factory=dict)


def _build_vision():
    """Load the two-stage pipeline; fail loudly if an artifact is missing."""
    return TwoStageDetector()


@asynccontextmanager
async def lifespan(app: FastAPI):
    services = {}
    errors = {}
    for name, factory in (
        ("vision", _build_vision),
        ("asr", VoskService),
        ("tts", PiperService),
        ("agent", LocalAgent),
    ):
        try:
            services[name] = factory()
            log.info("%s ready", name)
        except Exception as exc:  # keep other local capabilities available
            errors[name] = str(exc)
            log.exception("%s unavailable", name)
    if "vision" in services:
        await asyncio.to_thread(services["vision"].warmup)
    if "tts" in services:
        await asyncio.to_thread(services["tts"].warmup)
    app.state.services = services
    app.state.service_errors = errors
    app.state.settings = SettingsStore(settings_path())
    app.state.chats = ChatStore(config.DATA / "chats.json")
    app.state.metrics = MetricsStore(config.DATA / "metrics.jsonl")
    app.state.started_at = time.time()
    app.state.frames = FrameState()
    app.state.ledger = CountLedger(config.DATA / "ledger.json")
    app.state.reminders = ReminderStore(config.DATA / "reminders.json")
    app.state.expenses = ExpenseStore(config.DATA / "expenses.json")
    app.state.wallet = WalletStore(config.DATA / "wallet.json")
    app.state.delivered_news = set()
    yield


app = FastAPI(title="Acompaña", version="1.0.0", lifespan=lifespan)


def _service(request: Request, name: str):
    service = request.app.state.services.get(name)
    if service is None:
        detail = request.app.state.service_errors.get(name, f"{name} no disponible")
        raise HTTPException(503, detail)
    return service


async def _analyze(request: Request, data: bytes, announcer: TemporalAnnouncer, persistent=False) -> dict:
    detector = _service(request, "vision")
    settings = request.app.state.settings.snapshot()
    threshold = float(settings["confidence_threshold"])
    result = await asyncio.to_thread(
        detector.detect, data, threshold, float(settings["candidate_threshold"])
    )
    request.app.state.frames.update(data, result, persistent=persistent)
    announcement = announcer.update(result)
    ledger: CountLedger = request.app.state.ledger
    if persistent:
        result["count"] = ledger.snapshot().as_dict()
        result["announcement"] = announcement
        request.app.state.metrics.record_vision(result, threshold, persistent=True)
        return result

    denominations = [int(det["denomination"]) for det in result.get("detections", [])]
    if len(denominations) > 1:
        update = ledger.observe(denominations)
    elif announcer.stable:
        update = ledger.observe(denominations)
    else:
        update = ledger.observe([])
    result["count"] = update.as_dict()
    if update.counting:
        if update.added:
            announcement = {
                "text": (
                    f"{denomination_to_words(update.added)}. "
                    f"Llevas {amount_to_words(update.total)}."
                )
            }
        elif announcement and (
            announcement.get("text", "").startswith("Veo más de un billete")
            or announcement.get("kind") == "nudge"
        ):
            pass
        else:
            announcement = None
    if not settings.get("announce_detections", True):
        announcement = None
    result["announcement"] = announcement
    request.app.state.metrics.record_vision(result, threshold, persistent=False)
    return result


def _count_summary(update: CountUpdate, detail: bool = True) -> str:
    if update.count == 0:
        return "Todavía no has contado billetes."
    label = "billete" if update.count == 1 else "billetes"
    if update.count == 1:
        return f"Llevas {amount_to_words(update.total)} en 1 {label}."
    if not detail:
        return f"Llevas {amount_to_words(update.total)} en {update.count} {label}."
    detail_text = " y ".join(
        f"{count} de {denomination_to_words(value, include_currency=False)}"
        for value, count in sorted(update.by_denomination.items(), reverse=True)
    )
    return f"Llevas {amount_to_words(update.total)} en {update.count} {label}: {detail_text}."


@app.get("/api/health")
async def health(request: Request):
    services = request.app.state.services
    vision = services.get("vision")
    settings = request.app.state.settings.snapshot()
    return {
        "local": True,
        "version": "1.0.0",
        "uptime_s": round(time.time() - request.app.state.started_at, 1),
        "vision": {
            "ready": vision is not None,
            "model": "YOLO26n 1 clase + clasificador" if vision is not None else None,
            "classes": 7,
            "threshold": settings["confidence_threshold"],
            "camera_fps": settings["camera_fps"],
            "announce": settings["announce_detections"],
            "inference_ms": round(vision.median_inference_ms, 2) if vision and vision.last_inference_ms > 0 else None,
        },
        "asr": {
            "ready": "asr" in services,
            "model": "Vosk large es" if "small" not in config.VOSK_MODEL.name else "Vosk small es",
        },
        "tts": {"ready": "tts" in services, "model": "Piper es_MX-ald-medium"},
        "agent": {
            "ready": (
                await asyncio.to_thread(services["agent"].ping) if "agent" in services else False
            ),
            "model": config.OLLAMA_MODEL,
        },
        "chats": request.app.state.chats.stats(),
        "errors": request.app.state.service_errors,
    }


@app.post("/api/vision")
async def vision_frame(request: Request):
    data = await request.body()
    if len(data) > config.MAX_FRAME_BYTES:
        raise HTTPException(413, "Frame demasiado grande")
    try:
        return await _analyze(request, data, TemporalAnnouncer(), persistent=True)
    except VisionError as exc:
        raise HTTPException(415, str(exc)) from exc


@app.websocket("/ws/vision")
async def vision_socket(websocket: WebSocket):
    await websocket.accept()
    announcer = TemporalAnnouncer()
    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            data = message.get("bytes")
            if data is None:
                continue
            try:
                result = await _analyze(websocket, data, announcer)
                await websocket.send_json(result)
            except VisionError as exc:
                await websocket.send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        return


@app.websocket("/ws/asr")
async def asr_socket(websocket: WebSocket):
    await websocket.accept()
    service = _service(websocket, "asr")
    recognizer = service.recognizer()
    metrics: MetricsStore = websocket.app.state.metrics
    stopping = False
    continuous = False
    finalize_task: asyncio.Task | None = None
    last_partial = ""
    last_partial_at = 0.0
    session_started = time.monotonic()
    last_audio_at: float | None = None
    last_final_at = session_started
    partials = 0
    hands_free = False

    def record_final(text: str) -> None:
        nonlocal session_started, last_audio_at, last_final_at, partials
        now = time.monotonic()
        final_ms = (now - last_audio_at) * 1000 if last_audio_at is not None else None
        metrics.record(
            "asr",
            ms=round((now - session_started) * 1000, 1),
            final_ms=round(final_ms, 1) if final_ms is not None else None,
            partials=partials,
            chars=len(text or ""),
            hands_free=hands_free,
            ok=bool((text or "").strip()),
        )
        session_started = now
        last_audio_at = None
        last_final_at = now
        partials = 0

    async def finalize() -> None:
        nonlocal stopping, last_partial, last_partial_at
        await asyncio.sleep(0.2)
        if not stopping:
            return
        final_text = service.text(recognizer.FinalResult())
        if last_partial and len(last_partial.split()) > len(final_text.split()):
            final_text = last_partial
        last_partial = ""
        last_partial_at = 0.0
        record_final(final_text)
        try:
            await websocket.send_json({"type": "final", "text": final_text})
        except (RuntimeError, WebSocketDisconnect):
            pass
        stopping = False

    async def process_audio(audio: bytes) -> None:
        nonlocal stopping, finalize_task, last_partial, last_partial_at, last_audio_at, partials
        last_audio_at = time.monotonic()
        if recognizer.AcceptWaveform(audio):
            text = service.text(recognizer.Result())
            final_text = text or last_partial
            if last_partial and len(last_partial.split()) > len(final_text.split()):
                final_text = last_partial
            last_partial = ""
            last_partial_at = 0.0
            if final_text:
                if continuous:
                    log.info("asr final chars=%d", len(final_text))
                record_final(final_text)
                await websocket.send_json(
                    {"type": "final" if continuous else "partial", "text": final_text}
                )
        else:
            text = service.text(recognizer.PartialResult(), partial=True)
            now = time.monotonic()
            if text:
                if text != last_partial:
                    last_partial = text
                    last_partial_at = now
                    partials += 1
                await websocket.send_json({"type": "partial", "text": text})
            if (
                continuous
                and not stopping
                and last_partial
                and last_partial_at
                and now - last_partial_at >= 1.0
            ):
                final_text = service.text(recognizer.Result()) or last_partial
                if last_partial and len(last_partial.split()) > len(final_text.split()):
                    final_text = last_partial
                last_partial = ""
                last_partial_at = 0.0
                if final_text:
                    log.info("asr idle final chars=%d", len(final_text))
                    record_final(final_text)
                    await websocket.send_json({"type": "final", "text": final_text})
        if (
            continuous
            and not stopping
            and last_partial
            and time.monotonic() - last_final_at >= 8.0
        ):
            final_text = service.text(recognizer.Result()) or last_partial
            if last_partial and len(last_partial.split()) > len(final_text.split()):
                final_text = last_partial
            last_partial = ""
            last_partial_at = 0.0
            log.info("asr max segment final chars=%d", len(final_text))
            record_final(final_text)
            await websocket.send_json({"type": "final", "text": final_text})
        if stopping:
            if finalize_task is not None and not finalize_task.done():
                finalize_task.cancel()
            finalize_task = asyncio.create_task(finalize())

    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            audio = message.get("bytes")
            if audio is not None:
                await process_audio(audio)
                continue
            text_message = message.get("text") or ""
            try:
                command = json.loads(text_message)
            except ValueError:
                command = {}
            if command.get("type") == "start":
                continuous = True
                hands_free = bool(command.get("hands_free"))
                log.info("asr continuous start hands_free=%s", hands_free)
                continue
            if command.get("type") == "stop":
                if stopping:
                    continue
                stopping = True
                if finalize_task is None or finalize_task.done():
                    finalize_task = asyncio.create_task(finalize())
                continue
    except WebSocketDisconnect:
        return
    finally:
        if finalize_task is not None and not finalize_task.done():
            finalize_task.cancel()


@app.post("/api/tts")
async def synthesize(request: Request, payload: SpeechRequest):
    service = _service(request, "tts")
    started = time.perf_counter()
    try:
        audio = await asyncio.to_thread(service.synthesize, payload.text)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    request.app.state.metrics.record(
        "tts",
        ms=round((time.perf_counter() - started) * 1000, 1),
        chars=len(payload.text),
        ok=len(audio) > 100,
    )
    return Response(
        audio,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store", "Content-Disposition": 'inline; filename="acompania.wav"'},
    )


def _money_response(result: dict | None, expected_text: str) -> str:
    if not result or not result.get("detections"):
        return "Todavía no veo un billete con suficiente confianza. Acerca uno solo a la cámara."
    detections = result["detections"]
    if len(detections) > 1:
        return "Veo más de un billete. Para no equivocarnos, preséntalos de a uno."
    detection = detections[0]
    value = int(detection["denomination"])
    if expected_text.strip():
        try:
            expected = parse_spanish_amount(expected_text)
            if expected != value:
                return f"No. Veo un billete de {denomination_to_words(value)}, no de {denomination_to_words(expected) if expected in {1000,2000,5000,10000,20000,50000,100000} else str(expected) + ' pesos'}."
            return f"Sí. El billete visible es de {denomination_to_words(value)}."
        except ValueError:
            return f"Veo un billete de {denomination_to_words(value)}, pero no entendí el valor que quieres comparar."
    confidence = round(float(detection["confidence"]) * 100)
    return f"Veo un billete de {denomination_to_words(value)}, con {confidence} por ciento de confianza."


def _help_text() -> str:
    return (
        "Puedo identificar un billete, contar billetes, llevar la billetera y los gastos, "
        "calcular vueltos, poner recordatorios y alarmas a una hora, temporizadores, decirte la hora, "
        "cuánto falta para una hora y conversar. También puedes decir abre la cámara, activa manos libres, "
        "abre los chats, abre las métricas, abre los ajustes, lee la pantalla, estado del sistema o "
        "autodiagnóstico. Cada llamada queda en un chat aparte. "
        "Prueba: recuérdame mañana a las cuatro y media de la mañana tomar agua; pon una alarma a las cinco "
        "de la tarde; ¿qué hora es?; cancela el recordatorio de tomar agua."
    )


def _delay_text(seconds: int) -> str:
    if seconds < 60:
        return "un segundo" if seconds == 1 else f"{cardinal_to_words(seconds)} segundos"
    minutes, rest = divmod(seconds, 60)
    if rest:
        return f"{cardinal_to_words(minutes)} minutos y {cardinal_to_words(rest)} segundos"
    return "un minuto" if minutes == 1 else f"{cardinal_to_words(minutes)} minutos"


async def _agent_turn_core(request: Request, payload: AgentRequest, persist: bool = True):
    started = time.perf_counter()
    agent = _service(request, "agent")
    chats: ChatStore = request.app.state.chats
    metrics: MetricsStore = request.app.state.metrics
    settings_store: SettingsStore = request.app.state.settings
    settings = settings_store.snapshot()
    if payload.chat_id:
        history = [
            {"role": item["role"], "content": item["content"][:2_000]}
            for item in chats.messages(payload.chat_id)
            if item.get("role") in {"user", "assistant"}
        ][-8:]
    else:
        history = [
            {"role": item.get("role"), "content": str(item.get("content", ""))[:2_000]}
            for item in payload.history
            if item.get("role") in {"user", "assistant"}
        ]
    decision = await asyncio.to_thread(agent.decide, payload.text.strip(), history)
    action = decision.action
    response_text = decision.content
    speak = response_text
    count_payload = None
    detection_meta = None
    tool_meta = None
    settings_changed = False
    ledger: CountLedger | None = getattr(request.app.state, "ledger", None)
    reminders: ReminderStore | None = getattr(request.app.state, "reminders", None)
    expenses: ExpenseStore | None = getattr(request.app.state, "expenses", None)
    wallet: WalletStore | None = getattr(request.app.state, "wallet", None)

    # The count intent is deterministic, exactly like the phone.
    if ledger is not None and ledger.counting:
        intent = agent.classify_count_intent(payload.text)
        if action == "count_stop" and agent.is_count_question(payload.text):
            action = "none"
        if action not in {"count_start", "count_total", "count_add"}:
            if intent == "stop":
                action = "count_stop"
            elif intent == "continue":
                action = "count_continue"

    if action == "threshold_set":
        value = round(max(50, min(99, int(decision.arguments.get("value", 90)))) / 100, 3)
        settings = settings_store.update({"confidence_threshold": value})
        settings_changed = True
        response_text = f"Umbral en {int(round(value * 100))} por ciento."
        speak = response_text
    elif action == "threshold_delta":
        delta = float(decision.arguments.get("delta", 0.05))
        value = round(
            max(0.50, min(0.99, float(settings["confidence_threshold"]) + delta)), 3
        )
        settings = settings_store.update({"confidence_threshold": value})
        settings_changed = True
        direction = "Subí" if delta > 0 else "Bajé"
        response_text = f"{direction} el umbral a {int(round(value * 100))} por ciento."
        speak = response_text
    elif action == "announce_on":
        settings = settings_store.update({"announce_detections": True})
        settings_changed = True
        response_text = "Anuncios de billetes activados."
        speak = response_text
    elif action == "announce_off":
        settings = settings_store.update({"announce_detections": False})
        settings_changed = True
        response_text = "Anuncios de billetes desactivados. Puedes preguntarme por el billete cuando quieras."
        speak = response_text
    elif action == "interface_voice_on":
        settings = settings_store.update({"interface_voice": True})
        settings_changed = True
        response_text = "Voz de la interfaz activada."
        speak = response_text
    elif action == "interface_voice_off":
        settings = settings_store.update({"interface_voice": False})
        settings_changed = True
        response_text = "Voz de la interfaz desactivada. Las respuestas del asistente siguen sonando."
        speak = response_text
    elif action == "low_power_on":
        settings = settings_store.update({"low_power": True})
        settings_changed = True
        response_text = "Modo bajo consumo activado. La cámara baja a dos fotogramas por segundo."
        speak = response_text
    elif action == "low_power_off":
        settings = settings_store.update({"low_power": False})
        settings_changed = True
        response_text = "Modo bajo consumo desactivado."
        speak = response_text
    elif action == "context_on":
        settings = settings_store.update({"context_mode": "last"})
        settings_changed = True
        response_text = "Contexto entre llamadas activado. Recordaré la llamada anterior."
        speak = response_text
    elif action == "context_off":
        settings = settings_store.update({"context_mode": "off"})
        settings_changed = True
        response_text = "Contexto desactivado. Cada llamada será un chat aparte."
        speak = response_text
    elif action == "text_large":
        settings = settings_store.update({"text_scale": 1.3})
        settings_changed = True
        response_text = "Texto más grande."
        speak = response_text
    elif action == "text_normal":
        settings = settings_store.update({"text_scale": 1.0})
        settings_changed = True
        response_text = "Texto normal."
        speak = response_text
    elif action == "theme_light":
        settings = settings_store.update({"theme": "light"})
        settings_changed = True
        response_text = "Tema claro."
        speak = response_text
    elif action == "theme_dark":
        settings = settings_store.update({"theme": "dark"})
        settings_changed = True
        response_text = "Tema oscuro."
        speak = response_text
    elif action == "view_chats":
        response_text = "Abro los chats."
        speak = response_text
    elif action == "view_metrics":
        response_text = "Abro las métricas."
        speak = response_text
    elif action == "view_settings":
        response_text = "Abro los ajustes."
        speak = response_text
    elif action == "view_help":
        response_text = "Abro la ayuda."
        speak = response_text
    elif action == "view_now":
        response_text = "Vuelvo al inicio."
        speak = response_text
    elif action == "read_view":
        response_text = "Leo la pantalla."
        speak = ""
    elif action == "system_status":
        response_text = "Reviso el estado del sistema."
        speak = response_text
    elif action == "chat_last":
        response_text = "Abro la última llamada."
        speak = response_text
    elif action == "self_test":
        response_text = "Ejecutando el autodiagnóstico."
        speak = response_text
    elif action == "open_onboarding":
        response_text = "Abro la guía."
        speak = response_text
    elif action == "inspect_money":
        _, result = request.app.state.frames.snapshot()
        response_text = _money_response(result, decision.arguments.get("expected_amount_text", ""))
        speak = response_text
        if result and result.get("detections"):
            detection = result["detections"][0]
            detection_meta = {
                "denomination": int(detection["denomination"]),
                "confidence": float(detection["confidence"]),
                "box_px": detection.get("box_px"),
                "classifier_confidence": detection.get("classifier_confidence"),
            }

    elif action == "count_start" and ledger is not None:
        count_payload = ledger.start().as_dict()
        response_text = (
            "Modo conteo activado. Conteo en cero. Muestra un billete a la vez y te diré el total. "
            "Di termina de contar cuando termines."
        )
        speak = response_text
    elif action == "count_add" and ledger is not None:
        if not ledger.counting:
            response_text = "Primero activa el modo contar. Di empieza a contar."
        else:
            _, result = request.app.state.frames.snapshot(max_age=5)
            detections = (result or {}).get("detections") or []
            if len(detections) != 1:
                response_text = (
                    "No veo un solo billete estable. Acércalo, mejora la luz y vuelve a intentar."
                )
            else:
                value = int(detections[0]["denomination"])
                update = ledger.add_manual(value)
                count_payload = update.as_dict()
                response_text = f"Conté {denomination_to_words(value)}. {_count_summary(update, detail=False)}"
        speak = response_text
    elif action == "count_continue" and ledger is not None:
        count_payload = ledger.snapshot().as_dict()
        response_text = "Sigo contando. " + _count_summary(ledger.snapshot(), detail=False)
        speak = response_text
    elif action == "count_stop" and ledger is not None:
        count_payload = ledger.stop().as_dict()
        response_text = "Conteo terminado. " + _count_summary(ledger.snapshot())
        speak = response_text
    elif action == "count_total" and ledger is not None:
        count_payload = ledger.snapshot().as_dict()
        response_text = _count_summary(ledger.snapshot(), detail=False)
        speak = response_text
    elif action == "ledger_undo" and ledger is not None:
        before = ledger.snapshot()
        count_payload = ledger.undo().as_dict()
        response_text = (
            "No había nada que deshacer."
            if before.count == 0
            else "Quité el último billete. " + _count_summary(ledger.snapshot(), detail=False)
        )
        speak = response_text
    elif action == "ledger_reset" and ledger is not None:
        count_payload = ledger.reset().as_dict()
        response_text = "Conteo reiniciado. Llevas cero pesos."
        speak = response_text
    elif action == "wallet_open" and wallet is not None:
        if decision.arguments.get("from_count") and ledger is not None:
            cash = ledger.snapshot().total
        else:
            cash = int(decision.arguments.get("cash", 0) or 0)
        if cash <= 0:
            response_text = "Dime con cuánto efectivo empiezas. Por ejemplo: empecé el día con cien mil pesos."
        else:
            summary = wallet.open_cash(cash)
            response_text = (
                f"Billetera abierta con {amount_to_words(summary['opening_cash'])}. "
                "Cada compra que anotes se descontará de ese efectivo."
            )
        speak = response_text
    elif action == "wallet_add" and wallet is not None:
        cash = int(decision.arguments.get("amount", 0) or 0)
        if cash <= 0:
            response_text = "Dime cuánto agregas a la billetera."
        else:
            summary = wallet.add_cash(cash)
            response_text = (
                f"Agregué {amount_to_words(cash)} a la billetera. "
                f"Tienes {amount_to_words(summary['opening_cash'])} y "
                f"te quedan {amount_to_words(summary['remaining'])}."
            )
        speak = response_text
    elif action == "wallet_summary" and wallet is not None:
        summary = wallet.summary(expenses)
        if summary["opened_at"] <= 0:
            response_text = "Todavía no has abierto la billetera hoy. Dime con cuánto efectivo empiezas."
        else:
            purchases = 1 if summary['purchases'] == 1 else summary['purchases']
            label = "compra" if purchases == 1 else "compras"
            response_text = (
                f"Tienes {amount_to_words(summary['opening_cash'])}, "
                f"has gastado {amount_to_words(summary['spent'])} en "
                f"{purchases} {label}. "
                f"Te quedan {amount_to_words(summary['remaining'])}."
            )
        speak = response_text
    elif action == "wallet_history" and wallet is not None:
        history = wallet.history(limit=5)
        if not history:
            response_text = "Todavía no hay movimientos de billetera."
        else:
            parts = []
            for item in reversed(history):
                when = spoken_datetime(datetime.fromtimestamp(item["at"]).astimezone())
                if item["kind"] == "open":
                    parts.append(f"Abrí la billetera {when} con {amount_to_words(item['balance_after'])}.")
                elif item["kind"] == "add":
                    parts.append(f"Agregué {amount_to_words(item['amount'])} {when}.")
                else:
                    parts.append(f"Reinicié la billetera {when}.")
            response_text = " ".join(parts)
        speak = response_text
    elif action == "wallet_reset" and wallet is not None:
        wallet.reset()
        if expenses is not None:
            expenses.clear_today()
        response_text = "Billetera y compras de hoy reiniciadas."
        speak = response_text
    elif action == "memory":
        field = str(decision.arguments.get("field", "last_user"))
        recent = chats.list(limit=1)
        messages = chats.messages(recent[0]["id"]) if recent else []
        if field == "last_answer":
            answer = next((item["content"] for item in reversed(messages) if item["role"] == "assistant"), "")
            response_text = f"Mi última respuesta fue: {answer}" if answer else "Todavía no tengo una respuesta anterior."
        elif field == "last_expense" and expenses is not None:
            today = expenses.today()
            if not today:
                response_text = "Hoy no has anotado ningún gasto."
            else:
                item = today[-1]
                response_text = f"El último gasto fue {amount_to_words(item.amount)} en {item.concept}."
        elif field == "summary":
            titles = [item["title"] for item in chats.list(limit=3)]
            response_text = (
                "Esto es lo último que hablamos: " + "; ".join(titles) + "."
                if titles else "Todavía no tenemos una conversación para resumir."
            )
        else:
            question = next((item["content"] for item in reversed(messages) if item["role"] == "user"), "")
            response_text = f"Lo último que me preguntaste fue: {question}" if question else "Todavía no me has preguntado nada."
        speak = response_text
    elif action == "weather":
        city = str(decision.arguments.get("city", "") or "").strip() or None
        response_text = await asyncio.to_thread(online_weather, city)
        speak = response_text
    elif action == "news":
        count = max(1, min(5, int(decision.arguments.get("count", 1) or 1)))
        topic = str(decision.arguments.get("topic", "") or "").strip() or None
        delivered = request.app.state.delivered_news
        items = await asyncio.to_thread(online_news, topic, 10)
        fresh = [item for item in items if item not in delivered]
        if not fresh:
            response_text = "No pude consultar noticias nuevas. Revisa la conexión o intenta más tarde."
        else:
            selected = fresh[:count]
            delivered.update(selected)
            body = " ".join(
                f"{index}) {title}" for index, title in enumerate(selected, start=1)
            ) if len(selected) > 1 else selected[0]
            response_text = ("Titulares: " if len(selected) > 1 else "Titular: ") + body
        speak = response_text
    elif action == "expense_add" and expenses is not None:
        amount = int(decision.arguments.get("amount", 0))
        concept = str(decision.arguments.get("concept", "gasto"))
        expense = expenses.add(amount, concept)
        today = expenses.today()
        total = sum(item.amount for item in today)
        response_text = (
            f"Anoté un gasto de {amount_to_words(expense.amount)}. "
            f"Hoy llevas {amount_to_words(total)} en gastos."
            if expense.concept == "gasto"
            else f"Anoté {amount_to_words(expense.amount)} en {expense.concept}. "
            f"Hoy llevas {amount_to_words(total)} en gastos."
        )
        speak = response_text
    elif action == "expense_total" and expenses is not None:
        today = expenses.today()
        total = sum(item.amount for item in today)
        if not today:
            response_text = "Hoy no has anotado gastos."
        else:
            label = "gasto" if len(today) == 1 else "gastos"
            response_text = f"Hoy has gastado {amount_to_words(total)} en {len(today)} {label}."
        speak = response_text
    elif action == "expense_list" and expenses is not None:
        today = expenses.today()
        if not today:
            response_text = "Hoy no has anotado gastos."
        else:
            parts = [f"{item.concept}, {amount_to_words(item.amount)}" for item in today[-5:]]
            response_text = "Hoy: " + "; ".join(parts) + "."
        speak = response_text
    elif action == "calc_sum":
        amounts = decision.arguments.get("amounts", [])
        if len(amounts) < 2:
            response_text = "Dime al menos dos montos. Por ejemplo: cuánto es cinco mil más veinte mil."
        else:
            response_text = f"La suma es {amount_to_words(sum(amounts))}."
        speak = response_text
    elif action == "calc_percent":
        rate = decision.arguments.get("rate", 0)
        base = decision.arguments.get("base", 0)
        result = int(round(base * rate / 100))
        response_text = f"El {rate} por ciento de {amount_to_words(base)} es {amount_to_words(result)}."
        speak = response_text
    elif action == "calc_math":
        left = decision.arguments.get("left", 0)
        right = decision.arguments.get("right", 0)
        operator = decision.arguments.get("operator", "mul")
        if operator == "mul":
            result = int(round(left * right))
        elif operator == "div":
            result = int(round(left / right)) if right else 0
        else:
            result = int(left - right)
        if result < 0:
            response_text = f"El resultado es menos {amount_to_words(-result)}."
        else:
            response_text = f"El resultado es {amount_to_words(result)}."
        speak = response_text
    elif action == "calc_change":
        paid = decision.arguments.get("paid")
        price = decision.arguments.get("price")
        if not paid or not price:
            response_text = "Dime con cuánto pagaste y cuánto vale. Por ejemplo: pagué con cincuenta mil y vale treinta y dos mil."
        else:
            change = paid - price
            response_text = (
                f"Te devuelven {amount_to_words(change)}."
                if change >= 0
                else f"Faltan {amount_to_words(-change)}."
            )
        speak = response_text
    elif action == "help":
        response_text = _help_text()
        speak = response_text
    elif action == "time":
        tool_result = await asyncio.to_thread(system_time)
        scope = decision.arguments.get("scope", "time")
        response_text = await asyncio.to_thread(
            agent.phrase_time, payload.text, tool_result, scope
        )
        speak = response_text
        tool_meta = {
            "tool": "system_time",
            "iso": tool_result["iso"],
            "spoken": tool_result["spoken"],
            "timezone": tool_result["timezone"],
        }
    elif action == "time_until":
        due_at = decision.arguments.get("due_at")
        if due_at is None:
            response_text = "Dime para qué hora. Por ejemplo: ¿cuánto falta para las cinco de la tarde?"
        else:
            response_text = until_sentence(datetime.fromtimestamp(float(due_at)).astimezone())
        speak = response_text
    elif action == "reminder_set" and reminders is not None:
        text = str(decision.arguments.get("text", "Recordatorio"))
        kind = str(decision.arguments.get("kind", "recordatorio"))
        due_at = decision.arguments.get("due_at")
        if due_at is not None:
            reminder = reminders.add_at(text, float(due_at), kind=kind)
        else:
            delay = int(decision.arguments.get("delay_seconds", 0))
            reminder = reminders.add(text, delay, kind=kind)
        when = spoken_datetime(datetime.fromtimestamp(reminder.due_at).astimezone())
        if text.lower() in {kind, "recordatorio", "alarma", "temporizador"}:
            response_text = f"Listo. {kind.capitalize()} para {when}."
        else:
            label = {
                "recordatorio": "Te recuerdo",
                "alarma": "Alarma para",
                "temporizador": "Temporizador para",
            }.get(kind, "Te recuerdo")
            response_text = f"Listo. {label} {text}, {when}."
        speak = response_text
    elif action == "reminder_list" and reminders is not None:
        pending = reminders.pending()
        if not pending:
            response_text = "No tienes recordatorios pendientes."
        else:
            parts = [
                f"{item.kind} de {item.text} {spoken_datetime(datetime.fromtimestamp(item.due_at).astimezone())}"
                for item in pending[:5]
            ]
            response_text = "Tienes " + "; ".join(parts) + "."
        speak = response_text
    elif action == "reminder_cancel" and reminders is not None:
        query = str(decision.arguments.get("query", "")).strip()
        removed = reminders.cancel_matching(query)
        if not removed:
            response_text = f"No encontré un recordatorio que coincida con {query}." if query else "No había recordatorios que cancelar."
        elif len(removed) == 1:
            response_text = f"Cancelé el {removed[0].kind} de {removed[0].text}."
        else:
            response_text = f"Cancelé {len(removed)} recordatorios que coincidían."
        speak = response_text
    elif action == "reminder_reschedule" and reminders is not None:
        due_at = decision.arguments.get("due_at")
        if due_at is None:
            response_text = "Dime la nueva hora del recordatorio."
        else:
            query = str(decision.arguments.get("query", "")).strip()
            kind = decision.arguments.get("kind") if not query else None
            matches = reminders.reschedule_matching(
                query, float(due_at), kind=kind
            )
            when = spoken_datetime(datetime.fromtimestamp(float(due_at)).astimezone())
            if not matches:
                response_text = "No encontré ese recordatorio."
            elif len(matches) == 1:
                response_text = f"Moví el {matches[0].kind} de {matches[0].text} para {when}."
            else:
                response_text = f"Moví {len(matches)} recordatorios para {when}."
        speak = response_text
    elif action == "reminder_cancel_last" and reminders is not None:
        kind = decision.arguments.get("kind")
        pending = reminders.pending()
        if kind:
            pending = [item for item in pending if item.kind == kind]
        if not pending:
            response_text = "No tienes recordatorios pendientes."
        else:
            last = pending[-1]
            reminders.cancel_id(last.id)
            response_text = f"Cancelé el último: {last.kind} de {last.text}."
        speak = response_text
    elif action == "reminder_clear" and reminders is not None:
        removed = reminders.clear()
        response_text = (
            "No había recordatorios." if removed == 0 else f"Borré {removed} recordatorios."
        )
        speak = response_text
    elif action == "ledger_undo" and ledger is None:
        response_text = "El conteo no está disponible en este servidor."
        speak = response_text
    elif action == "camera_start":
        response_text = "Enciendo la cámara."
        speak = response_text
    elif action == "camera_stop":
        response_text = "Apago la cámara."
        speak = response_text
    elif action == "hands_free_start":
        response_text = "En esta página, mantén presionada la tecla Hablar mientras hablas."
        speak = response_text
    elif action == "hands_free_stop":
        response_text = "La tecla Hablar se usa manteniéndola presionada."
        speak = response_text
    elif action == "repeat_last":
        response_text = "Repito lo último."
        speak = ""
    elif action == "stop_audio":
        response_text = "Detengo el audio."
        speak = ""
    public_action = {"repeat_last": "repeat", "stop_audio": "stop"}.get(action, action)
    response_text = response_text or "Listo."
    status = "fallback" if decision.fallback else "ok"
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    meta = {
        "latency_ms": latency_ms,
        "fallback": bool(decision.fallback),
        "threshold": settings.get("confidence_threshold"),
        "view": payload.view,
        "model": "LFM2.5-1.2B-Instruct Q4_0",
    }
    if detection_meta:
        meta.update(detection_meta)
    if tool_meta:
        meta.update(tool_meta)
    chat = None
    if persist:
        chat = chats.append(
            payload.chat_id,
            payload.text.strip(),
            response_text,
            action=public_action,
            source=payload.source,
            status=status,
            meta=meta,
        )
        metrics.record(
            "agent",
            ms=latency_ms,
            action=public_action,
            source=payload.source,
            fallback=bool(decision.fallback),
            ok=status == "ok",
            chat_id=chat.id,
            text_len=len(payload.text),
            response_len=len(response_text),
            view=payload.view,
            tool=tool_meta["tool"] if tool_meta else None,
        )
    body = {
        "response": response_text,
        "action": public_action,
        "speak": speak,
        "fallback": decision.fallback,
        "status": status,
        "latency_ms": latency_ms,
        "chat": chat.as_dict() if chat else None,
        "settings": settings,
    }
    if count_payload is not None:
        body["count"] = count_payload
    if detection_meta:
        body["detection"] = detection_meta
    if tool_meta:
        body["tool"] = tool_meta
    return body


@app.post("/api/agent")
async def agent_turn(request: Request, payload: AgentRequest):
    clauses = split_commands(payload.text)
    if len(clauses) <= 1:
        return await _agent_turn_core(request, payload)

    started = time.perf_counter()
    results = []
    for clause in clauses:
        sub = await _agent_turn_core(
            request,
            payload.model_copy(update={"text": clause, "chat_id": None}),
            persist=False,
        )
        results.append(sub)
        if sub.get("action") == "clarify" or sub.get("status") == "error":
            break

    response = " ".join(
        item.get("response", "") for item in results if item.get("response")
    ).strip() or "No pude completar las órdenes."
    speak = " ".join(
        item.get("speak", "") for item in results if item.get("speak")
    ).strip() or response
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    tools = [item.get("action", "") for item in results if item.get("action")]
    chats: ChatStore = request.app.state.chats
    chat = chats.append(
        None,
        payload.text.strip(),
        response,
        action="multi",
        source=payload.source,
        status="ok",
        meta={"tools": ",".join(tools)},
    )
    request.app.state.metrics.record(
        "agent",
        ms=latency_ms,
        action="multi",
        source=payload.source,
        fallback=any(bool(item.get("fallback")) for item in results),
        ok=True,
        chat_id=chat.id,
        text_len=len(payload.text),
        response_len=len(response),
        view=payload.view,
        tool="multi",
    )
    body = {
        "response": response,
        "action": "multi",
        "speak": speak,
        "fallback": any(bool(item.get("fallback")) for item in results),
        "status": "ok",
        "latency_ms": latency_ms,
        "chat": chat.as_dict(),
        "settings": results[-1].get("settings") if results else None,
    }
    for key in ("count", "detection", "tool"):
        value = next(
            (item[key] for item in reversed(results) if item.get(key) is not None),
            None,
        )
        if value is not None:
            body[key] = value
    return body


@app.get("/api/chats")
async def chats_list(request: Request, query: str = "", limit: int = 100, offset: int = 0):
    chats: ChatStore = request.app.state.chats
    return {
        "chats": chats.list(query=query, limit=limit, offset=offset),
        "total": chats.stats()["total"],
    }


@app.post("/api/chats")
async def chats_create(request: Request, payload: ChatCreateRequest):
    chats: ChatStore = request.app.state.chats
    chat = chats.create(
        payload.user_text,
        payload.answer,
        action=payload.action,
        source=payload.source,
        status=payload.status,
        meta=payload.meta,
    )
    return chat.as_dict()


@app.get("/api/chats/export")
async def chats_export(request: Request, format: str = "md"):
    chats: ChatStore = request.app.state.chats
    fmt = format.lower()
    if fmt == "json":
        return Response(
            chats.export_json(),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="acompania-chats.json"'},
        )
    if fmt == "csv":
        return Response(
            chats.export_csv(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="acompania-chats.csv"'},
        )
    return Response(
        chats.export_markdown(),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="acompania-chats.md"'},
    )


@app.delete("/api/chats/{chat_id}")
async def chats_delete(request: Request, chat_id: str):
    removed = request.app.state.chats.delete(chat_id)
    if not removed:
        raise HTTPException(404, "Chat no encontrado")
    return {"removed": True, "id": chat_id}


@app.delete("/api/chats")
async def chats_clear(request: Request):
    return {"removed": request.app.state.chats.clear()}


@app.get("/api/chats/{chat_id}")
async def chats_get(request: Request, chat_id: str):
    chat = request.app.state.chats.get(chat_id)
    if chat is None:
        raise HTTPException(404, "Chat no encontrado")
    return chat


@app.get("/api/metrics")
async def metrics_summary(request: Request, window: str = "all", limit: int = 20):
    metrics: MetricsStore = request.app.state.metrics
    data = metrics.snapshot(window=window, limit=limit)
    data["chats"] = request.app.state.chats.stats()
    data["settings"] = request.app.state.settings.snapshot()
    return data


@app.post("/api/metrics/event")
async def metrics_event(request: Request, payload: MetricsEventRequest):
    request.app.state.metrics.record_ui(payload.name, **payload.data)
    return {"ok": True}


@app.get("/api/metrics/export")
async def metrics_export(request: Request, format: str = "json"):
    metrics: MetricsStore = request.app.state.metrics
    if format.lower() == "csv":
        return Response(
            metrics.export_csv(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="acompania-metricas.csv"'},
        )
    return Response(
        metrics.export_json(),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="acompania-metricas.json"'},
    )


@app.post("/api/metrics/reset")
async def metrics_reset(request: Request):
    request.app.state.metrics.reset()
    return {"ok": True}


@app.get("/api/settings")
async def settings_get(request: Request):
    store: SettingsStore = request.app.state.settings
    return {"settings": store.snapshot(), "effective_fps": store.effective_fps()}


@app.put("/api/settings")
async def settings_update(request: Request, payload: dict):
    store: SettingsStore = request.app.state.settings
    try:
        values = store.update(payload)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    request.app.state.metrics.record_ui("settings_change", keys=list(payload.keys()))
    return {"settings": values, "effective_fps": store.effective_fps()}


@app.get("/api/diagnostics")
async def system_diagnostics():
    return diagnostics.snapshot(force=True)


@app.get("/api/self-test")
async def self_test(request: Request):
    services = request.app.state.services
    settings = request.app.state.settings.snapshot()
    result = await asyncio.to_thread(
        run_self_test,
        services,
        settings,
        request.app.state.chats,
        request.app.state.metrics,
    )
    request.app.state.metrics.record("self_test", ok=result["ok"], ms=result["duration_ms"])
    return result


@app.delete("/api/reminders")
async def reminders_clear(request: Request):
    return {"removed": request.app.state.reminders.clear()}


@app.get("/api/ledger")
async def ledger_state(request: Request):
    return request.app.state.ledger.snapshot().as_dict()


@app.post("/api/ledger/start")
async def ledger_start(request: Request):
    return request.app.state.ledger.start().as_dict()


@app.post("/api/ledger/stop")
async def ledger_stop(request: Request):
    return request.app.state.ledger.stop().as_dict()


@app.post("/api/ledger/undo")
async def ledger_undo(request: Request):
    return request.app.state.ledger.undo().as_dict()


@app.post("/api/ledger/reset")
async def ledger_reset(request: Request):
    return request.app.state.ledger.reset().as_dict()


@app.post("/api/ledger/count")
async def ledger_count(request: Request):
    ledger: CountLedger = request.app.state.ledger
    if not ledger.counting:
        raise HTTPException(409, "Activa el modo contar antes de sumar un billete.")
    _, result = request.app.state.frames.snapshot(max_age=5)
    detections = (result or {}).get("detections") or []
    if len(detections) != 1:
        raise HTTPException(
            409,
            "No veo un solo billete estable. Acércalo, mejora la luz y vuelve a intentar.",
        )
    denomination = int(detections[0]["denomination"])
    update = ledger.add_manual(denomination)
    return {**update.as_dict(), "denomination": denomination}


@app.get("/api/reminders")
async def reminders_pending(request: Request):
    return {"reminders": [item.as_dict() for item in request.app.state.reminders.pending()]}


@app.get("/api/wallet")
async def wallet_summary(request: Request):
    wallet = request.app.state.wallet
    expenses = request.app.state.expenses
    return wallet.summary(expenses)


@app.get("/api/wallet/history")
async def wallet_history(request: Request, limit: int = 20):
    return {"movements": request.app.state.wallet.history(limit)}


@app.delete("/api/wallet")
async def wallet_reset(request: Request):
    request.app.state.wallet.reset()
    removed = request.app.state.expenses.clear_today()
    return {"remaining": request.app.state.wallet.summary(request.app.state.expenses), "expenses_removed": removed}


@app.get("/api/expenses")
async def expenses_today(request: Request):
    items = request.app.state.expenses.today()
    return {
        "expenses": [item.as_dict() for item in items],
        "total": sum(item.amount for item in items),
    }


@app.delete("/api/expenses")
async def expenses_clear(request: Request):
    return {"removed": request.app.state.expenses.clear()}


@app.get("/api/reminders/due")
async def reminders_due(request: Request):
    return {"reminders": [item.as_dict() for item in request.app.state.reminders.due()]}


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(config.WEB / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/audio-worklet.js", include_in_schema=False)
async def audio_worklet():
    return FileResponse(config.WEB / "audio-worklet.js", media_type="text/javascript")


@app.get("/manifest.webmanifest", include_in_schema=False)
async def manifest():
    return FileResponse(
        config.WEB / "manifest.webmanifest",
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/service-worker.js", include_in_schema=False)
async def service_worker():
    return FileResponse(
        config.WEB / "service-worker.js",
        media_type="text/javascript",
        headers={
            "Cache-Control": "no-cache",
            "Service-Worker-Allowed": "/",
        },
    )


app.mount("/static", StaticFiles(directory=config.WEB), name="static")
