"""Runtime settings for the local Acompaña assistant.

Settings are stored in a small JSON file so the kiosk keeps its threshold,
camera rate and voice preferences across restarts.  Every value is validated
before it is written; the API never trusts the browser.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path

from . import config

DEFAULTS: dict = {
    "confidence_threshold": float(config.CONFIDENCE_THRESHOLD),
    "candidate_threshold": 0.55,
    "camera_fps": 6,
    "announce_detections": True,
    "interface_voice": True,
    "context_mode": "off",
    "low_power": False,
    "theme": "dark",
    "text_scale": 1.0,
    "wake_word": "Acompaña",
}

FPS_VALUES = {2, 4, 6, 8}
CONTEXT_MODES = {"off", "last", "chat"}
THEMES = {"dark", "light", "auto"}
TEXT_SCALES = {1.0, 1.15, 1.3}


class SettingsStore:
    """Thread-safe, atomically persisted runtime settings."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._values = dict(DEFAULTS)
        self._load()

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._values)

    def update(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Los ajustes deben ser un objeto")
        with self._lock:
            candidate = dict(self._values)
            for key, value in payload.items():
                if key not in DEFAULTS:
                    continue
                candidate[key] = _validate(key, value, candidate)
            self._values = candidate
            self._save_locked()
            return dict(self._values)

    def reset(self) -> dict:
        with self._lock:
            self._values = dict(DEFAULTS)
            self._save_locked()
            return dict(self._values)

    def effective_fps(self) -> int:
        values = self.snapshot()
        if values["low_power"]:
            return 2
        return int(values["camera_fps"])

    def _load(self) -> None:
        if not self.path or not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                return
            candidate = dict(DEFAULTS)
            for key, value in payload.items():
                if key not in DEFAULTS:
                    continue
                try:
                    candidate[key] = _validate(key, value, candidate)
                except ValueError:
                    continue
            self._values = candidate
        except (OSError, ValueError, TypeError):
            self._values = dict(DEFAULTS)

    def _save_locked(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            )
            with handle:
                json.dump(self._values, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(handle.name, self.path)
        except OSError:
            pass


def _validate(key: str, value, current: dict):
    if key == "confidence_threshold":
        number = float(value)
        if not 0.50 <= number <= 0.995:
            raise ValueError("El umbral debe estar entre 50 % y 99,5 %")
        number = round(number, 3)
        if float(current.get("candidate_threshold", 0.55)) >= number:
            current["candidate_threshold"] = round(max(0.30, number - 0.05), 3)
        return number
    if key == "candidate_threshold":
        number = float(value)
        threshold = float(current.get("confidence_threshold", 0.90))
        if not 0.30 <= number < threshold:
            raise ValueError("El umbral de candidatos debe ser menor que el umbral")
        return round(number, 3)
    if key == "camera_fps":
        number = int(value)
        if number not in FPS_VALUES:
            raise ValueError("Los fotogramas por segundo deben ser 2, 4, 6 u 8")
        return number
    if key in {"announce_detections", "interface_voice", "low_power"}:
        if not isinstance(value, bool):
            raise ValueError(f"{key} debe ser verdadero o falso")
        return value
    if key == "context_mode":
        text = str(value).strip().lower()
        if text not in CONTEXT_MODES:
            raise ValueError("Modo de contexto inválido")
        return text
    if key == "theme":
        text = str(value).strip().lower()
        if text not in THEMES:
            raise ValueError("Tema inválido")
        return text
    if key == "text_scale":
        number = float(value)
        if number not in TEXT_SCALES:
            raise ValueError("Tamaño de texto inválido")
        return number
    if key == "wake_word":
        text = " ".join(str(value).split()).strip()[:40]
        return text or DEFAULTS["wake_word"]
    return value


def settings_path() -> Path:
    return config.DATA / "settings.json"
