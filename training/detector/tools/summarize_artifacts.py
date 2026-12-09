#!/usr/bin/env python3
"""Print markdown tables from the detector artifacts (no manual transcription)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts", type=Path, default=Path("training/detector/artifacts"))
    args = parser.parse_args()
    art = args.artifacts

    metrics = load(art / "metrics.json")
    subsets = load(art / "subset_recall.json")
    onnx_check = load(art / "onnx_check.json")
    local_check = load(art / "onnx_local_check.json")
    comparison = load(art / "comparison.json")
    train_meta = load(art / "train_meta.json")

    if train_meta:
        print("## Training\n")
        for key in ("model_used", "fallback_used", "epochs_completed", "train_minutes", "gpu", "ultralytics", "torch"):
            if key in train_meta:
                print(f"- {key}: {train_meta[key]}")
        print()

    if metrics:
        print("## Standard metrics\n")
        print("| Set | mAP50-95 | mAP50 | Precision (best F1) | Recall (best F1) |")
        print("|---|---:|---:|---:|---:|")
        for name, value in [("val", metrics["val"]), ("test", metrics["test"])] + list(metrics.get("rotated", {}).items()):
            print(
                f"| {name} | {value['map50_95']:.4f} | {value['map50']:.4f} | "
                f"{value['precision_best_f1']:.4f} | {value['recall_best_f1']:.4f} |"
            )
        print()

    if subsets:
        print("## Instance recall (IoU 0.5)\n")
        print("| Set | Subset | n GT | R@0.25 | R@0.50 | R@0.90 | 95% CI (R@0.25) |")
        print("|---|---|---:|---:|---:|---:|---|")
        for set_name, values in subsets["sets"].items():
            for subset, item in values["subsets"].items():
                if item["n_gt"] == 0:
                    continue
                print(
                    f"| {set_name} | {subset} | {item['n_gt']} | {item['recall_conf_0.25']:.4f} | "
                    f"{item['recall_conf_0.50']:.4f} | {item['recall_conf_0.90']:.4f} | "
                    f"[{item['recall_ci95_conf_0.25'][0]:.4f}, {item['recall_ci95_conf_0.25'][1]:.4f}] |"
                )
        print()
        print("## Image-level recall at conf 0.25 (all GT in the image detected)\n")
        print("| Set | Subset | images with GT | images all GT detected | image recall |")
        print("|---|---|---:|---:|---:|")
        for set_name, values in subsets["sets"].items():
            for subset, item in values["subsets"].items():
                if item["n_gt"] == 0:
                    continue
                images = item["images_with_gt"]
                all_detected = item["images_all_gt_detected_conf_0.25"]
                print(
                    f"| {set_name} | {subset} | {images} | {all_detected} | "
                    f"{(all_detected / images) if images else 0.0:.4f} |"
                )
        print()
        print("## TP/FP/FN at IoU 0.5\n")
        print("| Set | conf | TP | FP | FN | Precision | Recall |")
        print("|---|---:|---:|---:|---:|---:|---:|")
        for set_name, values in subsets["sets"].items():
            for conf, item in values["confusion"].items():
                print(
                    f"| {set_name} | {conf} | {item['tp']} | {item['fp']} | {item['fn']} | "
                    f"{item['precision']:.4f} | {item['recall']:.4f} |"
                )
        print()

    if comparison:
        print("## Old 7-class vs new single-class (fixed confidence, IoU 0.5)\n")
        print("| Model | conf | TP | FP | FN | Precision | Recall |")
        print("|---|---:|---:|---:|---:|---:|---:|")
        for model_key, label in (("old", "7-class"), ("new", "single-class")):
            if model_key not in comparison:
                continue
            for conf, item in comparison[model_key]["localization"].items():
                print(
                    f"| {label} | {conf} | {item['tp']} | {item['fp']} | {item['fn']} | "
                    f"{item['precision']:.4f} | {item['recall']:.4f} |"
                )
        print()

    if onnx_check:
        print("## ONNX\n")
        info = onnx_check["info"]
        print(f"- input: {info['inputs'][0]['shape']}")
        print(f"- output: {info['outputs'][0]['shape']}")
        print(f"- contract_ok: {onnx_check.get('contract_ok')}")
        print(f"- parity: {onnx_check.get('parity')}")
        print()

    if local_check:
        print("## Local sample check\n")
        print(f"- model: {local_check['model']}")
        print(f"- output: {local_check['output_shape']} | contract output_ok: {local_check['contract']['output_ok']}")
        for sample in local_check["samples"]:
            print(f"- {sample['sample']}: counts={sample['counts']} layout={sample['layout']}")
        print()


if __name__ == "__main__":
    main()
