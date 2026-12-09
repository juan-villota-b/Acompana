"""One-class banknote box detector exported by the Kaggle detector lane."""
from __future__ import annotations

import ast
import threading
import time
from collections import deque

import cv2
import numpy as np
import onnxruntime as ort

from . import config
from .vision import VisionError

BORDER_FRACTION = 0.03


def letterbox(image: np.ndarray) -> tuple[np.ndarray, float, int, int]:
    """Resize to 640x640 with gray padding and return the RGB float tensor."""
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


class OneClassBoxDetector:
    def __init__(self, model_path=config.DETECTOR_MODEL, threads=config.VISION_THREADS) -> None:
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
                f"Unexpected one-class detector contract: {self.input_shape} -> {self.output_shape}"
            )
        metadata = self.session.get_modelmeta().custom_metadata_map
        names = ast.literal_eval(metadata.get("names", "{0: 'billete'}"))
        if {int(key): str(value) for key, value in names.items()} != {0: "billete"}:
            raise VisionError(f"Unexpected one-class names: {names}")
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
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise VisionError("El frame no es una imagen JPEG válida")
        if image.shape[0] * image.shape[1] > config.MAX_FRAME_PIXELS:
            raise VisionError("El frame excede el límite de píxeles")
        return image

    def detect(
        self,
        data: bytes,
        threshold=config.CONFIDENCE_THRESHOLD,
        candidate_threshold=0.25,
    ) -> dict:
        image = self._decode(data)
        height, width = image.shape[:2]
        border = max(1, int(round(max(height, width) * BORDER_FRACTION)))
        padded = cv2.copyMakeBorder(
            image, border, border, border, border, cv2.BORDER_CONSTANT, value=(114, 114, 114)
        )
        tensor, scale, pad_x, pad_y = letterbox(padded)
        started = time.perf_counter()
        with self._lock:
            output = self.session.run(None, {self.input_name: tensor})[0]
        inference_ms = (time.perf_counter() - started) * 1000
        self.last_inference_ms = inference_ms
        self._timings.append(inference_ms)

        detections: list[dict] = []
        for row in output[0]:
            confidence = float(row[4])
            if confidence < candidate_threshold or not np.isfinite(row[:4]).all():
                continue
            x1 = ((float(row[0]) - pad_x) / scale - border) / width
            y1 = ((float(row[1]) - pad_y) / scale - border) / height
            x2 = ((float(row[2]) - pad_x) / scale - border) / width
            y2 = ((float(row[3]) - pad_y) / scale - border) / height
            x1, y1 = max(0.0, x1), max(0.0, y1)
            x2, y2 = min(1.0, x2), min(1.0, y2)
            if x2 - x1 < 0.005 or y2 - y1 < 0.005:
                continue
            detections.append(
                {
                    "class_id": 0,
                    "denomination": "billete",
                    "confidence": round(confidence, 5),
                    "box": [round(x1, 5), round(y1, 5), round(x2, 5), round(y2, 5)],
                }
            )
        detections.sort(key=lambda item: item["confidence"], reverse=True)
        detections = detections[: config.MAX_DETECTIONS]
        accepted = [item for item in detections if item["confidence"] >= threshold]
        candidates = [
            item for item in detections if candidate_threshold <= item["confidence"] < threshold
        ]
        status = "empty" if not accepted else "single" if len(accepted) == 1 else "multiple"
        return {
            "type": "detections",
            "inference_ms": round(inference_ms, 2),
            "median_inference_ms": round(self.median_inference_ms, 2),
            "width": width,
            "height": height,
            "threshold": threshold,
            "detections": accepted,
            "candidates": candidates,
            "status": status,
        }
