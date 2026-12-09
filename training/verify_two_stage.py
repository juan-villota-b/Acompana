#!/usr/bin/env python3
"""Verify the integrated detector + classifier on real samples.

    PYTHONPATH=. .venv/bin/python training/verify_two_stage.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.two_stage import TwoStageDetector  # noqa: E402


def check(path: Path, detector: TwoStageDetector, label: str) -> None:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    result = detector.detect(path.read_bytes())
    print(f"\n{label} ({path.name}, {image.shape[1]}x{image.shape[0]})")
    if not result["detections"]:
        print(f"  sin anuncio; candidatos={len(result['candidates'])}")
        return
    for item in result["detections"]:
        print(
            f"  {item['denomination']:,} final={item['confidence']:.3f} "
            f"caja={item['detector_confidence']:.3f} clase={item['classifier_confidence']:.3f}"
        )


def rotated(path: Path, angle: int, out: Path) -> Path:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    flags = {90: cv2.ROTATE_90_CLOCKWISE, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}[angle]
    cv2.imwrite(str(out), cv2.rotate(image, flags))
    return out


def main() -> None:
    detector = TwoStageDetector()
    samples = ROOT / "assets" / "samples"
    tmp = ROOT / "training" / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    for name in ("20000.jpg", "dos-billetes.jpg"):
        path = samples / name
        if not path.is_file():
            continue
        check(path, detector, "original")
        for angle in (90, 270):
            check(rotated(path, angle, tmp / f"{path.stem}_{angle}.jpg"), detector, f"rotada {angle}°")


if __name__ == "__main__":
    main()
