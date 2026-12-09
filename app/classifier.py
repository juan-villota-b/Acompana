"""Crop classifier for the second stage of the banknote pipeline."""
from __future__ import annotations

import threading

import cv2
import numpy as np
import onnxruntime as ort

from . import config

CLASS_ORDER = (100_000, 5_000, 50_000, 10_000, 2_000, 20_000, 1_000)
# Ultralytics classify_transforms uses mean=0, std=1 (only /255), not ImageNet stats.
MEAN = np.asarray([0.0, 0.0, 0.0], dtype=np.float32)
STD = np.asarray([1.0, 1.0, 1.0], dtype=np.float32)


def crop_normalized(image: np.ndarray, box, pad: float = 0.15) -> np.ndarray:
    height, width = image.shape[:2]
    x1, y1, x2, y2 = box
    px1, px2 = x1 * width, x2 * width
    py1, py2 = y1 * height, y2 * height
    box_w = max(1.0, px2 - px1)
    box_h = max(1.0, py2 - py1)
    px1 = max(0.0, px1 - pad * box_w)
    px2 = min(float(width), px2 + pad * box_w)
    py1 = max(0.0, py1 - pad * box_h)
    py2 = min(float(height), py2 + pad * box_h)
    return image[int(round(py1)) : int(round(py2)), int(round(px1)) : int(round(px2))]


def square_pad_resize(crop: np.ndarray, size: int = 256) -> np.ndarray:
    height, width = crop.shape[:2]
    side = max(height, width)
    canvas = np.full((side, side, 3), 114, dtype=np.uint8)
    oy = (side - height) // 2
    ox = (side - width) // 2
    canvas[oy : oy + height, ox : ox + width] = crop
    return cv2.resize(canvas, (size, size), interpolation=cv2.INTER_LANCZOS4)


def preprocess(bgr: np.ndarray, input_size: int = 224) -> np.ndarray:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    resized = cv2.resize(rgb, (input_size, input_size), interpolation=cv2.INTER_LINEAR)
    tensor = resized.astype(np.float32) / 255.0
    tensor = (tensor - MEAN) / STD
    return np.ascontiguousarray(tensor.transpose(2, 0, 1)[None])


class CropClassifier:
    def __init__(self, model_path=config.CLASSIFIER_MODEL, threads=config.VISION_THREADS) -> None:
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
        if len(self.input_shape) != 4 or int(self.input_shape[3]) != int(self.input_shape[2]):
            raise ValueError(f"Unexpected classifier input: {self.input_shape}")
        self.input_size = int(self.input_shape[2])
        if tuple(self.session.get_outputs()[0].shape) != (1, len(CLASS_ORDER)):
            raise ValueError(f"Unexpected classifier output: {self.session.get_outputs()[0].shape}")
        self._lock = threading.Lock()

    def _softmax(self, output: np.ndarray) -> np.ndarray:
        if abs(float(output.sum()) - 1.0) <= 1e-3:
            return output
        shifted = output - output.max()
        values = np.exp(shifted)
        return values / values.sum()

    def classify(self, crop_bgr: np.ndarray) -> tuple[int, float, np.ndarray]:
        square = square_pad_resize(crop_bgr, 256)
        tensor = preprocess(square, self.input_size)
        with self._lock:
            output = self.session.run(None, {self.input_name: tensor})[0][0]
        probabilities = self._softmax(np.asarray(output, dtype=np.float32))
        class_id = int(np.argmax(probabilities))
        return class_id, float(probabilities[class_id]), probabilities

    def classify_rotations(self, crop_bgr: np.ndarray) -> tuple[int, float, np.ndarray]:
        best = (0, -1.0, np.zeros(len(CLASS_ORDER), dtype=np.float32))
        for rotation in (
            None,
            cv2.ROTATE_90_CLOCKWISE,
            cv2.ROTATE_180,
            cv2.ROTATE_90_COUNTERCLOCKWISE,
        ):
            rotated = crop_bgr if rotation is None else cv2.rotate(crop_bgr, rotation)
            class_id, confidence, probabilities = self.classify(rotated)
            if confidence > best[1]:
                best = (class_id, confidence, probabilities)
        return best
