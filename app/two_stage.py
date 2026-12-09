"""Two-stage banknote pipeline: one-class boxes + crop classifier.

The box stage may be the legacy seven-class detector (its class label is
ignored) or the retrained one-class detector once its ONNX is available.
"""
from __future__ import annotations

import threading
import time
from collections import deque

import cv2
import numpy as np

from . import config
from .box_detector import OneClassBoxDetector
from .classifier import CLASS_ORDER, CropClassifier, crop_normalized
from .vision import VisionError, YOLO26Detector


class TwoStageDetector:
    def __init__(self, box_model=None, classifier_model=None, threads=config.VISION_THREADS) -> None:
        if box_model is not None:
            self.boxes = YOLO26Detector(box_model, threads=threads)
        elif config.DETECTOR_MODEL.is_file():
            self.boxes = OneClassBoxDetector(threads=threads)
        else:
            self.boxes = YOLO26Detector(threads=threads)
        self.classifier = CropClassifier(classifier_model or config.CLASSIFIER_MODEL, threads=threads)
        self._lock = threading.Lock()
        self._timings: deque[float] = deque(maxlen=30)
        self.last_inference_ms = 0.0

    @property
    def median_inference_ms(self) -> float:
        return float(np.median(self._timings)) if self._timings else 0.0

    def warmup(self) -> None:
        self.boxes.warmup()
        self.classifier.classify(np.full((224, 224, 3), 114, dtype=np.uint8))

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
        candidate_threshold=0.55,
    ) -> dict:
        image = self._decode(data)
        started = time.perf_counter()
        boxes = self.boxes.detect(data, threshold=0.25, candidate_threshold=0.25)
        detections: list[dict] = []
        candidates: list[dict] = []

        for item in boxes["detections"][: config.MAX_DETECTIONS]:
            x1, y1, x2, y2 = item["box"]
            box_px = max((x2 - x1) * image.shape[1], (y2 - y1) * image.shape[0])
            pad = 0.0 if box_px >= 160 else 0.05
            crop = crop_normalized(image, item["box"], pad=pad)
            if crop.size == 0:
                continue
            class_id, class_confidence, probabilities = self.classifier.classify_rotations(crop)
            order = np.argsort(probabilities)[::-1]
            margin = float(probabilities[order[0]] - probabilities[order[1]])
            combined = float(item["confidence"]) * float(class_confidence)
            small = box_px < 120
            ambiguous_5k = (
                class_id == 1
                and int(order[1]) in {3, 5}
                and margin < 0.60
            )
            payload = {
                "class_id": class_id,
                "denomination": CLASS_ORDER[class_id],
                "confidence": round(combined, 5),
                "box": item["box"],
                "detector_confidence": round(float(item["confidence"]), 5),
                "classifier_confidence": round(float(class_confidence), 5),
                "margin": round(margin, 5),
                "box_px": round(box_px, 1),
            }
            if combined >= threshold and not small and not ambiguous_5k:
                detections.append(payload)
            elif combined >= candidate_threshold:
                payload["reason"] = "small" if small else "ambiguous" if ambiguous_5k else "low"
                candidates.append(payload)

        inference_ms = (time.perf_counter() - started) * 1000
        self.last_inference_ms = inference_ms
        self._timings.append(inference_ms)
        detections.sort(key=lambda item: item["confidence"], reverse=True)
        status = "empty" if not detections else "single" if len(detections) == 1 else "multiple"
        return {
            "type": "detections",
            "inference_ms": round(inference_ms, 2),
            "median_inference_ms": round(self.median_inference_ms, 2),
            "width": boxes["width"],
            "height": boxes["height"],
            "threshold": threshold,
            "detections": detections,
            "candidates": sorted(candidates, key=lambda item: item["confidence"], reverse=True),
            "status": status,
        }
