"""Local Spanish ASR and neural TTS services."""
from __future__ import annotations

import io
import json
import threading
import wave
from collections import OrderedDict

from piper_tts import PiperVoice
from vosk import KaldiRecognizer, Model, SetLogLevel

from . import config

SetLogLevel(-1)


class VoskService:
    def __init__(self, model_path=config.VOSK_MODEL) -> None:
        self.model = Model(str(model_path))

    def recognizer(self) -> KaldiRecognizer:
        recognizer = KaldiRecognizer(self.model, 16_000)
        recognizer.SetWords(False)
        recognizer.SetPartialWords(False)
        return recognizer

    @staticmethod
    def text(result_json: str, partial=False) -> str:
        key = "partial" if partial else "text"
        return json.loads(result_json).get(key, "").strip()


class PiperService:
    def __init__(self, model_dir=config.PIPER_MODEL) -> None:
        self.voice = PiperVoice.load(
            model_dir / "es_MX-ald-medium.onnx",
            config_path=model_dir / "es_MX-ald-medium.onnx.json",
            use_cuda=False,
            espeak_data_dir=model_dir / "espeak-ng-data",
        )
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, bytes] = OrderedDict()

    def synthesize(self, text: str) -> bytes:
        clean = " ".join(text.split()).strip()
        if not clean:
            raise ValueError("Texto vacío para síntesis")
        if len(clean) > 6_000:
            clean = clean[:6_000]
        if clean in self._cache:
            self._cache.move_to_end(clean)
            return self._cache[clean]
        buffer = io.BytesIO()
        with self._lock:
            with wave.open(buffer, "wb") as wav_file:
                self.voice.synthesize_wav(clean, wav_file)
        payload = buffer.getvalue()
        self._cache[clean] = payload
        if len(self._cache) > 32:
            self._cache.popitem(last=False)
        return payload

    def warmup(self) -> None:
        self.synthesize("Acompaña listo.")
