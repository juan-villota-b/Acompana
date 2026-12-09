"""Runtime configuration for the local Acompaña MVP."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
WEB = ROOT / "src" / "web"
DATA = Path(os.getenv("ACOMPANA_DATA", str(ROOT / "data")))

VISION_MODEL = MODELS / "vision" / "billetes_yolo26n.onnx"
DETECTOR_MODEL = MODELS / "vision" / "billetes_detector.onnx"
CLASSIFIER_MODEL = MODELS / "vision" / "billetes_classifier.onnx"
_VOSK_ENV = os.getenv("VOSK_MODEL", "").strip()
VOSK_MODEL = Path(_VOSK_ENV) if _VOSK_ENV else MODELS / "voice" / "vosk-model-small-es-0.42"
PIPER_MODEL = MODELS / "voice" / "vits-piper-es_MX-ald-medium"
OCR_DATA = MODELS / "ocr"
LLM_MODEL = MODELS / "llm" / "LFM2.5-1.2B-Instruct-Q4_0.gguf"
LLAMA_SERVER = ROOT / "vendor" / "llama.cpp" / "build" / "bin" / "llama-server"

HOST = os.getenv("ACOMPANA_HOST", "127.0.0.1")
PORT = int(os.getenv("ACOMPANA_PORT", "8010"))
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8080/v1")
LLM_MODEL_NAME = os.getenv("LLM_MODEL_NAME", "lfm2.5-1.2b-instruct")

CONFIDENCE_THRESHOLD = float(os.getenv("VISION_CONFIDENCE", "0.90"))
VISION_THREADS = int(os.getenv("VISION_THREADS", "2"))
MAX_FRAME_BYTES = int(os.getenv("MAX_FRAME_BYTES", str(3 * 1024 * 1024)))
MAX_FRAME_PIXELS = int(os.getenv("MAX_FRAME_PIXELS", str(4_000_000)))
MAX_DETECTIONS = int(os.getenv("MAX_DETECTIONS", "5"))
OCR_PSM = int(os.getenv("OCR_PSM", "6"))
