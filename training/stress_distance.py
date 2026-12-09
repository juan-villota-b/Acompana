#!/usr/bin/env python3
"""Distance stress test for the deployed 7-class detector.

Shrinks the whole frame into a smaller central region (preserving aspect) and
pads it back to the original canvas. This mimics a banknote seen from farther
away: fewer pixels on the bill, same labels after the inverse transform.

Usage:
    PYTHONPATH=. .venv/bin/python training/stress_distance.py --limit 300
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import cv2
import numpy as np

from app.vision import DENOMINATIONS, YOLO26Detector

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(
    "/home/juan-david/Documentos/Semestre_VIII/TAM/proyecto final/data/processed/billetes_det_v2"
)
EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def read_labels(path: Path) -> list[tuple[int, float, float, float, float]]:
    labels = []
    if not path.exists():
        return labels
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 5:
            labels.append((int(float(parts[0])), *map(float, parts[1:])))
    return labels


def iou(a, b) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union else 0.0


def degrade(image: np.ndarray, scale: float) -> tuple[np.ndarray, float, int, int]:
    height, width = image.shape[:2]
    small_w = max(8, int(round(width * scale)))
    small_h = max(8, int(round(height * scale)))
    small = cv2.resize(image, (small_w, small_h), interpolation=cv2.INTER_AREA)
    canvas = np.full((height, width, 3), 114, dtype=np.uint8)
    x0 = (width - small_w) // 2
    y0 = (height - small_h) // 2
    canvas[y0 : y0 + small_h, x0 : x0 + small_w] = small
    return canvas, scale, x0, y0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=300)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--scales", type=float, nargs="+", default=[1.0, 0.5, 0.35, 0.25])
    parser.add_argument("--out", type=Path, default=ROOT / "training" / "distance_stress.json")
    args = parser.parse_args()

    images = sorted(p for p in (DATA / "images" / "test").iterdir() if p.suffix.lower() in EXTS)
    random.Random(args.seed).shuffle(images)
    images = images[: args.limit]
    detector = YOLO26Detector()
    results = {}

    for scale in args.scales:
        stats = {
            "images": 0,
            "gt": 0,
            "tp": 0,
            "fp": 0,
            "class_ok": 0,
            "confusion": {},
        }
        started = time.perf_counter()
        for image_path in images:
            labels = read_labels(DATA / "labels" / "test" / (image_path.stem + ".txt"))
            if not labels:
                continue
            image = cv2.imread(str(image_path))
            if image is None:
                continue
            canvas, factor, x0, y0 = degrade(image, scale)
            height, width = image.shape[:2]
            gt_boxes = []
            for cls, cx, cy, bw, bh in labels:
                px = cx * width * factor + x0
                py = cy * height * factor + y0
                gw = bw * width * factor
                gh = bh * height * factor
                gt_boxes.append(
                    (
                        cls,
                        (
                            (px - gw / 2) / width,
                            (py - gh / 2) / height,
                            (px + gw / 2) / width,
                            (py + gh / 2) / height,
                        ),
                    )
                )
            ok, encoded = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if not ok:
                continue
            if canvas.shape[0] * canvas.shape[1] > 1280 * 720:
                canvas = cv2.resize(canvas, (1280, 720), interpolation=cv2.INTER_AREA)
                ok, encoded = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if not ok:
                    continue
            result = detector.detect(encoded.tobytes(), threshold=0.25)
            predictions = result["detections"]
            stats["images"] += 1
            used = set()
            for cls, gt_box in gt_boxes:
                stats["gt"] += 1
                best = None
                for index, pred in enumerate(predictions):
                    if index in used:
                        continue
                    overlap = iou(gt_box, pred["box"])
                    if best is None or overlap > best[0]:
                        best = (overlap, index, pred)
                if best and best[0] >= 0.5:
                    used.add(best[1])
                    stats["tp"] += 1
                    if int(best[2]["class_id"]) == cls:
                        stats["class_ok"] += 1
                    else:
                        key = f"{DENOMINATIONS[cls]}->{best[2]['denomination']}"
                        stats["confusion"][key] = stats["confusion"].get(key, 0) + 1
            stats["fp"] += max(0, len(predictions) - len(used))
        stats["seconds"] = round(time.perf_counter() - started, 2)
        stats["recall"] = round(stats["tp"] / stats["gt"], 4) if stats["gt"] else None
        stats["precision"] = (
            round(stats["tp"] / (stats["tp"] + stats["fp"]), 4)
            if stats["tp"] + stats["fp"]
            else None
        )
        stats["class_accuracy"] = round(stats["class_ok"] / stats["tp"], 4) if stats["tp"] else None
        stats.pop("_encoded", None)
        results[str(scale)] = stats
        print(json.dumps({scale: stats}, ensure_ascii=False))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
