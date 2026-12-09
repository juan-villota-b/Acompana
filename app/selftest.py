"""Closed-loop self test used by the evaluation screen and the API.

Each check is intentionally small and side-effect free: the temporary chat is
deleted immediately, and no reminder, expense or ledger entry is created.
"""
from __future__ import annotations

import time

from . import config, diagnostics


def _check(checks: list[dict], name: str, label: str, fn) -> None:
    started = time.perf_counter()
    try:
        detail = fn()
        ok = True
    except Exception as exc:  # report the failure, never break the endpoint
        detail = f"{type(exc).__name__}: {exc}"
        ok = False
    checks.append(
        {
            "id": name,
            "label": label,
            "ok": ok,
            "detail": detail if isinstance(detail, str) else str(detail),
            "ms": round((time.perf_counter() - started) * 1000, 1),
        }
    )


def run_self_test(services: dict, settings: dict, chats, metrics) -> dict:
    started = time.perf_counter()
    checks: list[dict] = []
    configured_threshold = float(
        settings.get("confidence_threshold", config.CONFIDENCE_THRESHOLD)
    )
    # The self-test validates the model at its documented evaluation threshold,
    # independently of the user's current announcement threshold.
    threshold = 0.90
    samples = config.ROOT / "assets" / "samples"

    def vision_check(filename: str, expected: set[int]):
        detector = services.get("vision")
        if detector is None:
            raise RuntimeError("El modelo de visión no está cargado")
        path = samples / filename
        if not path.is_file():
            raise FileNotFoundError(filename)
        result = detector.detect(path.read_bytes(), threshold=threshold)
        found = {int(item["denomination"]) for item in result.get("detections", [])}
        if found != expected:
            raise AssertionError(f"esperaba {sorted(expected)}, obtuve {sorted(found)}")
        return f"{filename}: {sorted(found)}"

    _check(
        checks,
        "vision_20k",
        "Visión · billete de 20.000",
        lambda: vision_check("20000.jpg", {20_000}),
    )
    _check(
        checks,
        "vision_10k",
        "Visión · billete de 10.000",
        lambda: vision_check("10000.jpg", {10_000}),
    )
    _check(
        checks,
        "vision_two",
        "Visión · dos billetes",
        lambda: vision_check("dos-billetes.jpg", {5_000, 100_000}),
    )

    def tts_check():
        tts = services.get("tts")
        if tts is None:
            raise RuntimeError("La voz no está cargada")
        audio = tts.synthesize("Prueba de voz de Acompaña.")
        if audio[:4] != b"RIFF" or len(audio) < 2_000:
            raise AssertionError("El audio no es un WAV válido")
        return f"WAV de {len(audio)} bytes"

    _check(checks, "tts", "Voz · síntesis local", tts_check)

    def asr_check():
        asr = services.get("asr")
        if asr is None:
            raise RuntimeError("La escucha no está cargada")
        recognizer = asr.recognizer()
        return f"Vosk listo ({type(recognizer).__name__})"

    _check(checks, "asr", "Escucha · Vosk local", asr_check)

    def agent_check():
        agent = services.get("agent")
        if agent is None:
            raise RuntimeError("El agente no está cargado")
        time_decision = agent.decide("¿Qué hora es?", [])
        math_decision = agent.decide("¿Cuánto es cinco mil más veinte mil?", [])
        if time_decision.action != "time":
            raise AssertionError(f"hora: {time_decision.action}")
        if math_decision.action != "calc_sum":
            raise AssertionError(f"suma: {math_decision.action}")
        return "Rutas determinísticas de hora y suma"

    _check(checks, "agent", "Agente · rutas críticas", agent_check)

    def chat_check():
        chat = chats.create(
            "Prueba interna de chats",
            "Respuesta interna",
            action="self_test",
            source="self_test",
            status="ok",
        )
        loaded = chats.get(chat.id)
        if not loaded or loaded["title"] != "Prueba interna de chats":
            raise AssertionError("No pude leer el chat recién creado")
        chats.delete(chat.id)
        return f"Chat {chat.id} creado, leído y borrado"

    _check(checks, "chats", "Datos · chats separados", chat_check)

    def metrics_check():
        before = metrics.snapshot(limit=1)["totals"]["events"]
        metrics.record("self_test", ok=True, ms=0.1)
        after = metrics.snapshot(limit=1)["totals"]["events"]
        if after <= before:
            raise AssertionError("La métrica no se registró")
        return "Evento de métrica registrado"

    _check(checks, "metrics", "Datos · métricas", metrics_check)

    def settings_check():
        if not isinstance(settings, dict) or "confidence_threshold" not in settings:
            raise AssertionError("Ajustes incompletos")
        return (
            f"Evaluación {threshold:.0%}, anuncio {configured_threshold:.0%}, "
            f"{settings.get('camera_fps')} fps"
        )

    _check(checks, "settings", "Configuración · ajustes", settings_check)

    def diagnostics_check():
        value = diagnostics.snapshot(force=True)
        if not value.get("platform"):
            raise AssertionError("Sin plataforma")
        memory = value.get("memory", {})
        if not memory.get("total_bytes"):
            raise AssertionError("Sin memoria")
        return f"{value['platform']['machine']}, {memory['used_percent']}% RAM"

    _check(checks, "diagnostics", "Sistema · recursos", diagnostics_check)

    ok = all(check["ok"] for check in checks)
    return {
        "ok": ok,
        "checks": checks,
        "ran_at": time.time(),
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "threshold": threshold,
        "configured_threshold": configured_threshold,
        "samples": str(samples),
    }
