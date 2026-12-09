#!/usr/bin/env python3
"""Post-hoc distance analysis using normalized box area (independent of image resolution).

The notebook's quartile breakdown uses crop pixels, which are confounded by source
image resolution. This script joins artifacts/test_predictions.csv with the local
test labels and repeats the breakdown with sqrt(box_w * box_h), a normalized
proxy for distance (smaller box in frame = farther away).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

NAMES = ["100.000", "5.000", "50.000", "10.000", "2.000", "20.000", "1.000"]
CLASS_FOLDERS = ["0_100000", "1_5000", "2_50000", "3_10000", "4_2000", "5_20000", "6_1000"]


def safe_stem(stem: str, limit: int = 48) -> str:
    if len(stem) <= limit:
        return stem
    digest = hashlib.sha1(stem.encode("utf-8")).hexdigest()[:10]
    return f"{stem[: limit - 11]}_{digest}"


def load_boxes(labels_dir: Path):
    rows = {}
    for label_path in sorted(labels_dir.glob("*.txt")):
        for index, line in enumerate(label_path.read_text(encoding="utf-8").splitlines()):
            parts = line.split()
            if len(parts) != 5:
                continue
            class_id, cx, cy, width, height = parts
            key = f"{safe_stem(label_path.stem)}__l{index:02d}.jpg"
            rows[key] = {
                "class_id": int(class_id),
                "class_folder": CLASS_FOLDERS[int(class_id)],
                "sqrt_area": math.sqrt(float(width) * float(height)),
                "native_vertical": float(height) > float(width),
            }
    return rows


def summarize(pairs):
    n = len(pairs)
    correct = sum(1 for true, pred in pairs if true == pred)
    per_class = defaultdict(lambda: {"n": 0, "correct": 0})
    cm = [[0] * 7 for _ in range(7)]
    for true, pred in pairs:
        per_class[true]["n"] += 1
        per_class[true]["correct"] += int(true == pred)
        cm[true][pred] += 1
    return {
        "n": n,
        "accuracy": correct / n if n else None,
        "per_class_recall": {
            NAMES[i]: (per_class[i]["correct"] / per_class[i]["n"] if per_class[i]["n"] else None) for i in range(7)
        },
        "pair_5000_20000": {
            "true_5000_pred_20000": cm[1][5],
            "true_20000_pred_5000": cm[5][1],
            "true_5000_total": sum(cm[1]),
            "true_20000_total": sum(cm[5]),
            "rate_5000_as_20000": (cm[1][5] / sum(cm[1])) if sum(cm[1]) else None,
            "rate_20000_as_5000": (cm[5][1] / sum(cm[5])) if sum(cm[5]) else None,
        },
        "confusion_matrix": cm,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", default="training/classifier/artifacts/test_predictions.csv")
    parser.add_argument("--dataset", default="/home/juan-david/Documentos/Semestre_VIII/TAM/proyecto final/data/processed/billetes_det_v2")
    parser.add_argument("--out", default="training/classifier/artifacts/distance_analysis_normalized.json")
    args = parser.parse_args()

    predictions_path = Path(args.predictions)
    dataset = Path(args.dataset)
    output = Path(args.out)
    boxes = load_boxes(dataset / "labels" / "test")

    pairs = []
    missing = 0
    with predictions_path.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            key = Path(row["crop_file"]).name
            meta = boxes.get(key)
            if meta is None:
                missing += 1
                continue
            pairs.append((int(row["true_index"]), int(row["pred_index"]), meta["sqrt_area"], meta["native_vertical"]))

    if not pairs:
        raise SystemExit("no se pudo unir predictions con labels; revisa el dataset local")

    values = sorted(pair[2] for pair in pairs)
    edges = [values[int(len(values) * q)] for q in (0.25, 0.50, 0.75)]
    bins = [[], [], [], []]
    for true, pred, area, vertical in pairs:
        index = sum(area > edge for edge in edges)
        bins[index].append((true, pred, area, vertical))

    result = {
        "source_predictions": str(predictions_path),
        "dataset": str(dataset),
        "matched": len(pairs),
        "missing_from_local_labels": missing,
        "normalized_box_area_quartile_edges": edges,
        "note": "sqrt(w*h) con w,h normalizados por el tamaño de la imagen; menor = más lejos.",
        "overall": summarize([(t, p) for t, p, _, _ in pairs]),
        "quartiles": [],
    }
    for index, rows in enumerate(bins):
        if not rows:
            continue
        summary = summarize([(true, pred) for true, pred, _, _ in rows])
        summary["quartile"] = index + 1
        summary["sqrt_area_min"] = min(row[2] for row in rows)
        summary["sqrt_area_max"] = max(row[2] for row in rows)
        summary["native_vertical_fraction"] = sum(1 for row in rows if row[3]) / len(rows)
        result["quartiles"].append(summary)

    # Native orientation on the real test set.
    by_orientation = {}
    for label, flag in (("native_vertical", True), ("native_horizontal", False)):
        rows = [(true, pred) for true, pred, _, vertical in pairs if vertical is flag]
        if rows:
            by_orientation[label] = summarize(rows)
    result["by_native_orientation"] = by_orientation

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
