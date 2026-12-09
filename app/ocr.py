"""Spanish OCR over the latest in-memory camera frame."""
from __future__ import annotations

import csv
import io
import shutil
import subprocess
import time

import cv2
import numpy as np

from . import config


class OcrError(RuntimeError):
    pass


class SpanishOcr:
    def __init__(self, data_dir=config.OCR_DATA) -> None:
        self.data_dir = data_dir
        self.executable = shutil.which("tesseract")
        if not self.executable:
            raise OcrError("Tesseract no está instalado")
        if not (data_dir / "spa.traineddata").is_file():
            raise OcrError("Falta el modelo español de Tesseract")

    @staticmethod
    def _parse_tsv(payload: str) -> dict:
        rows = csv.DictReader(io.StringIO(payload), delimiter="\t")
        lines = {}
        confidences = []
        significant = []
        for row in rows:
            if row.get("level") != "5":
                continue
            word = (row.get("text") or "").strip()
            try:
                confidence = float(row.get("conf") or -1)
            except ValueError:
                continue
            if not word or confidence < 0:
                continue
            key = (row["block_num"], row["par_num"], row["line_num"])
            lines.setdefault(key, []).append(word)
            confidences.append(confidence)
            if confidence >= 25 and sum(char.isalnum() for char in word) >= 3:
                significant.append(word)
        text = "\n".join(" ".join(lines[key]) for key in sorted(lines)).strip()
        average = sum(confidences) / len(confidences) if confidences else 0.0
        if not significant or average < 30:
            text = ""
        return {"text": text[:6_000], "confidence": round(average, 2)}

    def read(self, jpeg: bytes) -> dict:
        image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise OcrError("No hay una imagen válida para OCR")
        height, width = image.shape[:2]
        if max(height, width) > 1600:
            scale = 1600 / max(height, width)
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        ok, encoded = cv2.imencode(".png", enhanced)
        if not ok:
            raise OcrError("No se pudo preparar la imagen para OCR")
        started = time.perf_counter()
        try:
            process = subprocess.run(
                [
                    self.executable,
                    "stdin",
                    "stdout",
                    "--tessdata-dir",
                    str(self.data_dir),
                    "-l",
                    "spa",
                    "--oem",
                    "1",
                    "--psm",
                    str(config.OCR_PSM),
                    "-c",
                    "tessedit_create_tsv=1",
                ],
                input=encoded.tobytes(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=15,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise OcrError("El OCR tardó demasiado; intenta con menos texto") from exc
        elapsed_ms = (time.perf_counter() - started) * 1000
        if process.returncode:
            message = process.stderr.decode("utf-8", errors="replace").strip()
            raise OcrError(f"Tesseract falló: {message}")
        result = self._parse_tsv(process.stdout.decode("utf-8", errors="replace"))
        return {**result, "elapsed_ms": round(elapsed_ms, 2)}
