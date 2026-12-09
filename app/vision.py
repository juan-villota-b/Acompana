"""YOLO26n ONNX inference and normalized banknote detections."""
from __future__ import annotations

import ast
import threading
import time
from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort

from . import config

DENOMINATIONS = (100_000, 5_000, 50_000, 10_000, 2_000, 20_000, 1_000)


class VisionError(RuntimeError):
    """An input frame or model output cannot be processed."""


@dataclass(frozen=True)
class Detection:
    class_id: int
    denomination: int
    confidence: float
    box: tuple[float, float, float, float]

    def as_dict(self) -> dict:
        return {
            "class_id": self.class_id,
            "denomination": self.denomination,
            "confidence": round(self.confidence, 5),
            "box": [round(value, 5) for value in self.box],
        }


class YOLO26Detector:
    def __init__(self, model_path=config.VISION_MODEL, threads=config.VISION_THREADS) -> None:
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.log_severity_level = 3
        self.session = ort.InferenceSession(
            str(model_path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name
        self.input_shape = tuple(self.session.get_inputs()[0].shape)
        self.output_shape = tuple(self.session.get_outputs()[0].shape)
        if self.input_shape != (1, 3, 640, 640) or self.output_shape != (1, 300, 6):
            raise VisionError(
                f"Unexpected YOLO26 contract: {self.input_shape} -> {self.output_shape}"
            )
        metadata = self.session.get_modelmeta().custom_metadata_map
        names = ast.literal_eval(metadata["names"])
        if {int(key): int(value) for key, value in names.items()} != dict(enumerate(DENOMINATIONS)):
            raise VisionError("The ONNX denomination map does not match the model card")
        self._lock = threading.Lock()
        self._timings: deque[float] = deque(maxlen=30)
        self.last_inference_ms = 0.0

    @property
    def median_inference_ms(self) -> float:
        return float(np.median(self._timings)) if self._timings else 0.0

    def warmup(self) -> None:
        tensor = np.full(self.input_shape, 114 / 255.0, dtype=np.float32)
        with self._lock:
            self.session.run(None, {self.input_name: tensor})

    def _decode(self, data: bytes) -> np.ndarray:
        if not data or len(data) > config.MAX_FRAME_BYTES:
            raise VisionError("Frame vacío o demasiado grande")
        array = np.frombuffer(data, dtype=np.uint8)
        image = cv2.imdecode(array, cv2.IMREAD_COLOR)
        if image is None:
            raise VisionError("El frame no es una imagen JPEG válida")
        if image.shape[0] * image.shape[1] > config.MAX_FRAME_PIXELS:
            raise VisionError("El frame excede el límite de píxeles")
        return image

    @staticmethod
    def _letterbox(image: np.ndarray) -> tuple[np.ndarray, float, int, int]:
        height, width = image.shape[:2]
        scale = min(640 / width, 640 / height)
        resized_w = max(1, min(640, int(round(width * scale))))
        resized_h = max(1, min(640, int(round(height * scale))))
        resized = cv2.resize(image, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
        pad_x = (640 - resized_w) // 2
        pad_y = (640 - resized_h) // 2
        canvas[pad_y : pad_y + resized_h, pad_x : pad_x + resized_w] = resized
        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        tensor = rgb.transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        return np.ascontiguousarray(tensor), scale, pad_x, pad_y

    @staticmethod
    def _project(
        rows: np.ndarray,
        width: int,
        height: int,
        scale: float,
        pad_x: int,
        pad_y: int,
        threshold: float,
    ) -> list[Detection]:
        detections: list[Detection] = []
        for row in rows:
            confidence = float(row[4])
            class_id = int(row[5])
            if confidence < threshold or not 0 <= class_id < len(DENOMINATIONS):
                continue
            coordinates = np.asarray(row[:4], dtype=np.float32)
            if not np.isfinite(coordinates).all():
                continue
            x1 = float(np.clip((row[0] - pad_x) / scale / width, 0.0, 1.0))
            y1 = float(np.clip((row[1] - pad_y) / scale / height, 0.0, 1.0))
            x2 = float(np.clip((row[2] - pad_x) / scale / width, 0.0, 1.0))
            y2 = float(np.clip((row[3] - pad_y) / scale / height, 0.0, 1.0))
            if x2 - x1 < 0.005 or y2 - y1 < 0.005:
                continue
            detections.append(
                Detection(class_id, DENOMINATIONS[class_id], confidence, (x1, y1, x2, y2))
            )
        detections.sort(key=lambda item: item.confidence, reverse=True)
        return detections[: config.MAX_DETECTIONS]

    def detect(self, data: bytes, threshold=config.CONFIDENCE_THRESHOLD, candidate_threshold=0.55) -> dict:
        image = self._decode(data)
        height, width = image.shape[:2]
        tensor, scale, pad_x, pad_y = self._letterbox(image)
        started = time.perf_counter()
        with self._lock:
            output = self.session.run(None, {self.input_name: tensor})[0]
        inference_ms = (time.perf_counter() - started) * 1000
        self.last_inference_ms = inference_ms
        self._timings.append(inference_ms)
        found = self._project(
            output[0], width, height, scale, pad_x, pad_y, min(threshold, candidate_threshold)
        )
        detections = [item for item in found if item.confidence >= threshold]
        candidates = [
            item
            for item in found
            if candidate_threshold <= item.confidence < threshold
        ]
        status = "empty" if not detections else "single" if len(detections) == 1 else "multiple"
        return {
            "type": "detections",
            "inference_ms": round(inference_ms, 2),
            "median_inference_ms": round(self.median_inference_ms, 2),
            "width": width,
            "height": height,
            "threshold": threshold,
            "detections": [item.as_dict() for item in detections],
            "candidates": [item.as_dict() for item in candidates],
            "status": status,
        }
