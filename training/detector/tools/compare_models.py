#!/usr/bin/env python3
"""Compare the 7-class ONNX detector with the new single-class box detector.

Both models are evaluated on the same test images and labels. For the old
model this reports two things separately:

1. localization (does the box match a banknote, ignoring class), and
2. denomination (did the predicted class match the ground-truth class).

That separation is the point of the two-stage architecture: the old model can
localize well and still fail the denomination. The new model only localizes.

Usage:
    python compare_models.py \
        --old-onnx models/vision/billetes_yolo26n.onnx \
        --new-onnx training/detector/artifacts/billetes_detector.onnx \
        --data-root "/path/to/billetes_det_v2" --split test \
        --out training/detector/artifacts/comparison.json
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
OLD_NAMES = ["100000", "5000", "50000", "10000", "2000", "20000", "1000"]
NEW_NAMES = ["billete"]


def list_images(directory: Path) -> list[Path]:
    return sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS)


def read_labels(path: Path) -> list[tuple[int, float, float, float, float]]:
    boxes = []
    if not path.exists():
        return boxes
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 5:
            boxes.append((int(float(parts[0])), *map(float, parts[1:])))
    return boxes


def letterbox(image: np.ndarray, size: int = 640) -> tuple[np.ndarray, float, int, int]:
    height, width = image.shape[:2]
    scale = min(size / width, size / height)
    resized_w = max(1, min(size, int(round(width * scale))))
    resized_h = max(1, min(size, int(round(height * scale))))
    resized = cv2.resize(image, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    pad_x = (size - resized_w) // 2
    pad_y = (size - resized_h) // 2
    canvas[pad_y : pad_y + resized_h, pad_x : pad_x + resized_w] = resized
    tensor = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)[None].astype(np.float32) / 255.0
    return np.ascontiguousarray(tensor), scale, pad_x, pad_y


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)), dtype=np.float64)
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    ix1 = np.maximum(a[:, None, 0], b[None, :, 0])
    iy1 = np.maximum(a[:, None, 1], b[None, :, 1])
    ix2 = np.minimum(a[:, None, 2], b[None, :, 2])
    iy2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(ix2 - ix1, 0, None) * np.clip(iy2 - iy1, 0, None)
    area_a = np.clip(a[:, 2] - a[:, 0], 0, None) * np.clip(a[:, 3] - a[:, 1], 0, None)
    area_b = np.clip(b[:, 2] - b[:, 0], 0, None) * np.clip(b[:, 3] - b[:, 1], 0, None)
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / union, 0.0)


def parse_end2end(output: np.ndarray, scale: float, pad_x: int, pad_y: int, width: int, height: int):
    rows = output[0]
    boxes = []
    for row in rows:
        confidence = float(row[4])
        if confidence < 0.001 or not np.isfinite(row[:6]).all():
            continue
        class_id = int(round(float(row[5])))
        x1 = float(np.clip((row[0] - pad_x) / scale / width, 0, 1)) * width
        y1 = float(np.clip((row[1] - pad_y) / scale / height, 0, 1)) * height
        x2 = float(np.clip((row[2] - pad_x) / scale / width, 0, 1)) * width
        y2 = float(np.clip((row[3] - pad_y) / scale / height, 0, 1)) * height
        if x2 > x1 and y2 > y1:
            boxes.append((x1, y1, x2, y2, confidence, class_id))
    return np.array(boxes, dtype=np.float64) if boxes else np.zeros((0, 6), dtype=np.float64)


def parse_raw(output: np.ndarray, scale: float, pad_x: int, pad_y: int, width: int, height: int):
    """Fallback for [1, 4+nc, N] raw YOLO output."""
    data = output[0].T  # (N, 4+nc)
    boxes_xywh = data[:, :4]
    scores = data[:, 4:]
    class_ids = scores.argmax(axis=1)
    confidences = scores.max(axis=1)
    keep = confidences >= 0.001
    boxes_xywh, confidences, class_ids = boxes_xywh[keep], confidences[keep], class_ids[keep]
    if len(boxes_xywh) == 0:
        return np.zeros((0, 6), dtype=np.float64)
    cx, cy, bw, bh = boxes_xywh.T
    x1 = (cx - bw / 2 - pad_x) / scale
    y1 = (cy - bh / 2 - pad_y) / scale
    x2 = (cx + bw / 2 - pad_x) / scale
    y2 = (cy + bh / 2 - pad_y) / scale
    boxes = np.stack([x1, y1, x2, y2, confidences, class_ids], axis=1)
    nms_boxes = [[float(x1[i]), float(y1[i]), float(x2[i] - x1[i]), float(y2[i] - y1[i])] for i in range(len(boxes))]
    indices = cv2.dnn.NMSBoxes(nms_boxes, confidences.astype(float).tolist(), 0.001, 0.7)
    indices = np.array(indices).reshape(-1) if len(indices) else np.zeros(0, dtype=int)
    return boxes[indices]


def predict(session, input_name, image, size=640):
    tensor, scale, pad_x, pad_y = letterbox(image, size)
    output = session.run(None, {input_name: tensor})[0]
    height, width = image.shape[:2]
    if output.ndim == 3 and output.shape[0] == 1 and output.shape[2] == 6:
        return parse_end2end(output, scale, pad_x, pad_y, width, height)
    if output.ndim == 3 and output.shape[0] == 1:
        return parse_raw(output, scale, pad_x, pad_y, width, height)
    raise ValueError(f"unsupported output shape {output.shape}")


def tags_for(box):
    _cls, cx, cy, bw, bh = box
    vertical = bh > bw
    area = bw * bh
    if area < 0.10:
        size = "small"
    elif area < 0.25:
        size = "medium"
    else:
        size = "large"
    return vertical, size


def subset_names_for(box) -> list[str]:
    vertical, size_tag = tags_for(box)
    names = ["all", "vertical" if vertical else "horizontal"]
    if size_tag == "small":
        names.append("small")
        if vertical:
            names.append("vertical_small")
    return names


def match_boxes(pred: np.ndarray, gt: list, width: int, height: int, iou_thr: float = 0.5):
    gt_xyxy = np.array(
        [
            [
                (cx - bw / 2) * width,
                (cy - bh / 2) * height,
                (cx + bw / 2) * width,
                (cy + bh / 2) * height,
            ]
            for _cls, cx, cy, bw, bh in gt
        ],
        dtype=np.float64,
    )
    pred_xyxy = pred[:, :4] if len(pred) else np.zeros((0, 4))
    ious = iou_matrix(pred_xyxy, gt_xyxy)
    pairs = []
    used_pred, used_gt = set(), set()
    if ious.size:
        for flat in np.argsort(ious, axis=None)[::-1]:
            pred_index, gt_index = np.unravel_index(int(flat), ious.shape)
            value = float(ious[pred_index, gt_index])
            if value < iou_thr:
                break
            if pred_index in used_pred or gt_index in used_gt:
                continue
            used_pred.add(int(pred_index))
            used_gt.add(int(gt_index))
            pairs.append((int(pred_index), int(gt_index), value))
    return pairs, used_pred, used_gt


def evaluate_session(
    session,
    input_name,
    images,
    data_root,
    split,
    thresholds,
    analyze_denomination: bool,
    size: int = 640,
):
    localization = {thr: {"tp": 0, "fp": 0, "fn": 0} for thr in thresholds}
    by_subset = {name: {thr: {"n_gt": 0, "tp": 0} for thr in thresholds} for name in ("all", "vertical", "horizontal", "small", "vertical_small")}
    confusion = np.zeros((len(OLD_NAMES), len(OLD_NAMES)), dtype=np.int64)
    subset_names_all = ("all", "vertical", "horizontal", "small", "vertical_small")
    subset_confusions = {
        name: np.zeros((len(OLD_NAMES), len(OLD_NAMES)), dtype=np.int64) for name in subset_names_all
    }
    subset_matched = {name: 0 for name in subset_names_all}
    subset_correct = {name: 0 for name in subset_names_all}
    denomination_total = 0
    denomination_correct = 0
    end_to_end_correct = 0
    total_gt = 0
    started = time.time()

    for index, path in enumerate(images):
        image = cv2.imread(str(path))
        if image is None:
            raise SystemExit(f"cannot read {path}")
        height, width = image.shape[:2]
        gt = read_labels(data_root / "labels" / split / f"{path.stem}.txt")
        pred = predict(session, input_name, image, size)
        pairs, used_pred, used_gt = match_boxes(pred, gt, width, height)
        total_gt += len(gt)
        for gt_index, box in enumerate(gt):
            for name in subset_names_for(box):
                for threshold in thresholds:
                    by_subset[name][threshold]["n_gt"] += 1
        for threshold in thresholds:
            selected = {p for p, _g, _v in pairs if pred[p, 4] >= threshold}
            for gt_index in range(len(gt)):
                if gt_index in used_gt:
                    pred_index = next(p for p, g, _v in pairs if g == gt_index)
                    if pred[pred_index, 4] >= threshold:
                        localization[threshold]["tp"] += 1
                        continue
                localization[threshold]["fn"] += 1
            localization[threshold]["fp"] += int((pred[:, 4] >= threshold).sum()) - len(selected)
            for gt_index, box in enumerate(gt):
                if gt_index in used_gt:
                    pred_index = next(p for p, g, _v in pairs if g == gt_index)
                    if pred[pred_index, 4] >= threshold:
                        for name in subset_names_for(box):
                            by_subset[name][threshold]["tp"] += 1
        # Denomination analysis only makes sense for the 7-class model.
        if analyze_denomination:
            for pred_index, gt_index, _value in pairs:
                if pred[pred_index, 4] < 0.25:
                    continue
                gt_cls = int(gt[gt_index][0])
                pred_cls = int(round(pred[pred_index, 5]))
                if not (0 <= gt_cls < len(OLD_NAMES) and 0 <= pred_cls < len(OLD_NAMES)):
                    continue
                confusion[gt_cls, pred_cls] += 1
                denomination_total += 1
                if gt_cls == pred_cls:
                    denomination_correct += 1
                for name in subset_names_for(gt[gt_index]):
                    subset_confusions[name][gt_cls, pred_cls] += 1
                    subset_matched[name] += 1
                    if gt_cls == pred_cls:
                        subset_correct[name] += 1
            end_to_end_correct += sum(
                1
                for pred_index, gt_index, _value in pairs
                if pred[pred_index, 4] >= 0.25
                and int(round(pred[pred_index, 5])) == int(gt[gt_index][0])
            )
        if (index + 1) % 500 == 0:
            print(f"  {index + 1}/{len(images)} images", flush=True)

    result = {
        "images": len(images),
        "instances": total_gt,
        "seconds": round(time.time() - started, 1),
        "localization": {
            f"{thr:.2f}": {
                **counts,
                "precision": round(counts["tp"] / (counts["tp"] + counts["fp"]), 6)
                if counts["tp"] + counts["fp"]
                else 0.0,
                "recall": round(counts["tp"] / (counts["tp"] + counts["fn"]), 6)
                if counts["tp"] + counts["fn"]
                else 0.0,
            }
            for thr, counts in localization.items()
        },
        "subsets": {
            name: {
                f"{thr:.2f}": {
                    "n_gt": values["n_gt"],
                    "tp": values["tp"],
                    "recall": round(values["tp"] / values["n_gt"], 6) if values["n_gt"] else 0.0,
                }
                for thr, values in subset.items()
            }
            for name, subset in by_subset.items()
        },
    }
    if analyze_denomination:
        result["denomination"] = {
            "matched_at_conf_025": denomination_total,
            "correct_among_matched": denomination_correct,
            "accuracy_among_matched": round(denomination_correct / denomination_total, 6)
            if denomination_total
            else 0.0,
            "end_to_end_correct": end_to_end_correct,
            "end_to_end_recall": round(end_to_end_correct / total_gt, 6) if total_gt else 0.0,
            "confusion_matrix_gt_rows": confusion.tolist(),
            "class_names": OLD_NAMES,
            "by_subset": {
                name: {
                    "matched_at_conf_025": subset_matched[name],
                    "correct_among_matched": subset_correct[name],
                    "accuracy_among_matched": round(subset_correct[name] / subset_matched[name], 6)
                    if subset_matched[name]
                    else 0.0,
                    "confusion_matrix_gt_rows": subset_confusions[name].tolist(),
                }
                for name in subset_names_all
            },
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--old-onnx", type=Path, required=True)
    parser.add_argument("--new-onnx", type=Path, default=None)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--split", default="test")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    images_dir = args.data_root / "images" / args.split
    images = list_images(images_dir)
    if args.limit:
        images = images[: args.limit]
    if not images:
        raise SystemExit(f"no images in {images_dir}")
    thresholds = (0.25, 0.50, 0.90)

    old_session = ort.InferenceSession(str(args.old_onnx), providers=["CPUExecutionProvider"])
    old_input = old_session.get_inputs()[0].name
    report = {
        "split": args.split,
        "thresholds": list(thresholds),
        "iou_threshold": 0.5,
        "old_model": {
            "path": str(args.old_onnx),
            "input_shape": old_session.get_inputs()[0].shape,
            "output_shape": old_session.get_outputs()[0].shape,
            "class_names": OLD_NAMES,
        },
    }
    print(f"evaluating old 7-class model on {len(images)} images", flush=True)
    report["old"] = evaluate_session(
        old_session, old_input, images, args.data_root, args.split, thresholds, analyze_denomination=True
    )

    if args.new_onnx:
        new_session = ort.InferenceSession(str(args.new_onnx), providers=["CPUExecutionProvider"])
        new_input = new_session.get_inputs()[0].name
        report["new_model"] = {
            "path": str(args.new_onnx),
            "input_shape": new_session.get_inputs()[0].shape,
            "output_shape": new_session.get_outputs()[0].shape,
            "class_names": NEW_NAMES,
        }
        print(f"evaluating new single-class model on {len(images)} images", flush=True)
        report["new"] = evaluate_session(
            new_session, new_input, images, args.data_root, args.split, thresholds, analyze_denomination=False
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2)[:6000])


if __name__ == "__main__":
    main()
