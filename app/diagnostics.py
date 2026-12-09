"""Lightweight system diagnostics for an Orange Pi / Raspberry Pi kiosk."""
from __future__ import annotations

import os
import platform
import shutil
import socket
import time
from pathlib import Path

from . import config

_CACHE: dict = {"at": 0.0, "value": None}
_CACHE_SECONDS = 2.0


def _read_text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _meminfo() -> dict:
    values: dict[str, int] = {}
    for line in _read_text("/proc/meminfo").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].endswith(":"):
            try:
                values[parts[0][:-1]] = int(parts[1]) * 1024
            except ValueError:
                continue
    total = values.get("MemTotal", 0)
    available = values.get("MemAvailable", values.get("MemFree", 0))
    return {
        "total_bytes": total,
        "available_bytes": available,
        "used_bytes": max(0, total - available),
        "used_percent": round((1 - available / total) * 100, 1) if total else None,
    }


def _temperature_c() -> float | None:
    candidates = [
        "/sys/class/thermal/thermal_zone0/temp",
        "/sys/class/thermal/thermal_zone1/temp",
        "/sys/class/hwmon/hwmon0/temp1_input",
    ]
    for candidate in candidates:
        text = _read_text(candidate)
        if not text:
            continue
        try:
            value = float(text)
        except ValueError:
            continue
        if value > 1000:
            value /= 1000.0
        if -20 <= value <= 150:
            return round(value, 1)
    return None


def _uptime_s() -> float | None:
    text = _read_text("/proc/uptime")
    if not text:
        return None
    try:
        return round(float(text.split()[0]), 1)
    except (ValueError, IndexError):
        return None


def _model_files() -> list[dict]:
    files: list[dict] = []
    for path in (
        config.DETECTOR_MODEL,
        config.CLASSIFIER_MODEL,
        config.VISION_MODEL,
        config.VOSK_MODEL,
        config.PIPER_MODEL / "es_MX-ald-medium.onnx",
        config.LLM_MODEL,
        config.LLAMA_SERVER,
    ):
        try:
            if path.is_dir():
                size = sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
                ready = path.is_dir()
            else:
                size = path.stat().st_size if path.is_file() else 0
                ready = path.is_file()
        except OSError:
            size = 0
            ready = False
        files.append(
            {
                "name": path.name,
                "path": str(path.relative_to(config.ROOT)) if path.is_relative_to(config.ROOT) else str(path),
                "bytes": size,
                "ready": ready,
            }
        )
    return files


def snapshot(force: bool = False) -> dict:
    now = time.monotonic()
    if not force and _CACHE["value"] is not None and now - _CACHE["at"] < _CACHE_SECONDS:
        return _CACHE["value"]
    disk = shutil.disk_usage(config.ROOT)
    try:
        load = list(os.getloadavg())
    except OSError:
        load = [0.0, 0.0, 0.0]
    value = {
        "generated_at": time.time(),
        "uptime_s": _uptime_s(),
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "hostname": socket.gethostname(),
            "cpu_count": os.cpu_count() or 1,
        },
        "cpu": {
            "load_1": round(load[0], 2),
            "load_5": round(load[1], 2),
            "load_15": round(load[2], 2),
            "percent": round(min(100.0, load[0] / max(1, os.cpu_count() or 1) * 100), 1),
        },
        "memory": _meminfo(),
        "temperature_c": _temperature_c(),
        "disk": {
            "total_bytes": disk.total,
            "free_bytes": disk.free,
            "used_bytes": disk.used,
            "used_percent": round(disk.used / disk.total * 100, 1) if disk.total else None,
        },
        "models": _model_files(),
        "data": {
            "chats_bytes": (config.DATA / "chats.json").stat().st_size
            if (config.DATA / "chats.json").is_file()
            else 0,
            "metrics_bytes": (config.DATA / "metrics.jsonl").stat().st_size
            if (config.DATA / "metrics.jsonl").is_file()
            else 0,
        },
        "local_only": True,
        "internet_required": False,
    }
    _CACHE["at"] = now
    _CACHE["value"] = value
    return value
