#!/usr/bin/env python3
"""Compute detector subset recall on val/test/rotated sets with ONNX Runtime.

This exists because the first Kaggle eval stage ran out of CUDA memory in the
Ultralytics predict pass after four validations. It uses the exported ONNX and
the exact same matching code as the training pipeline, on CPU, without CUDA.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kernel"))
sys.path.insert(0, str(HERE))

from compare_models import predict  # noqa: E402
from pipeline import list_images, read_labels, subset_stats  # noqa: E402


def markdown(path: Path, results: dict, thresholds: list[float]) -> None:
    lines = [
        "# Detector subset recall (ONNX, CPU)",
        "",
        "Instance-level recall with greedy IoU 0.5 matching. `n_gt` counts GT",
        "instances in the subset; `R@0.25` is the standard operating point.",
        "",
        "| Set | Subset | n GT | R@0.25 | R@0.50 | R@0.90 | 95% CI (R@0.25) |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for set_name, values in results.items():
        for subset, item in values["subsets"].items():
            if item["n_gt"] == 0:
                continue
            lines.append(
                f"| {set_name} | {subset} | {item['n_gt']} | "
                f"{item['recall_conf_0.25']:.4f} | {item['recall_conf_0.50']:.4f} | "
                f"{item['recall_conf_0.90']:.4f} | "
                f"[{item['recall_ci95_conf_0.25'][0]:.4f}, {item['recall_ci95_conf_0.25'][1]:.4f}] |"
            )
    lines += [
        "",
        "| Set | conf | TP | FP | FN | Precision | Recall |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for set_name, values in results.items():
        for conf, item in values["confusion"].items():
            lines.append(
                f"| {set_name} | {conf} | {item['tp']} | {item['fp']} | {item['fn']} | "
                f"{item['precision']:.4f} | {item['recall']:.4f} |"
            )
    lines += [
        "",
        "| Set | Subset | images with GT | images all GT detected @0.25 |",
        "|---|---|---:|---:|",
    ]
    for set_name, values in results.items():
        for subset, item in values["subsets"].items():
            if item["n_gt"] == 0:
                continue
            lines.append(
                f"| {set_name} | {subset} | {item['images_with_gt']} | "
                f"{item['images_all_gt_detected_conf_0.25']} |"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--onnx", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--rot-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, default=None)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    session = ort.InferenceSession(str(args.onnx), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    thresholds = (0.25, 0.50, 0.90)
    sets = {
        "val": (args.dataset / "images" / "val", args.dataset / "labels" / "val"),
        "test": (args.dataset / "images" / "test", args.dataset / "labels" / "test"),
        "test_rot090": (args.rot_root / "test_rot090" / "images", args.rot_root / "test_rot090" / "labels"),
        "test_rot270": (args.rot_root / "test_rot270" / "images", args.rot_root / "test_rot270" / "labels"),
    }
    results = {}
    for name, (images_dir, labels_dir) in sets.items():
        images = list_images(images_dir)
        if not images:
            raise SystemExit(f"no images in {images_dir}")
        started = time.time()
        predictions = {}
        labels = {}
        shapes = {}
        for index, path in enumerate(images):
            image = cv2.imread(str(path))
            if image is None:
                raise SystemExit(f"cannot read {path}")
            height, width = image.shape[:2]
            boxes = predict(session, input_name, image, args.imgsz)
            predictions[path.stem] = boxes[:, :5] if len(boxes) else np.zeros((0, 5))
            labels[path.stem] = read_labels(labels_dir / f"{path.stem}.txt")
            shapes[path.stem] = (width, height)
            if (index + 1) % 500 == 0:
                print(f"  {name}: {index + 1}/{len(images)}", flush=True)
        result = subset_stats(predictions, labels, shapes, thresholds, 0.50)
        result.update({"images": len(images), "instances": sum(map(len, labels.values()))})
        results[name] = result
        print(f"{name}: {len(images)} images, {result['instances']} instances in {time.time() - started:.1f}s", flush=True)

    payload = {"thresholds": list(thresholds), "iou_threshold": 0.50, "sets": results}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if args.markdown:
        markdown(args.markdown, results, list(thresholds))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
