#!/usr/bin/env python3
"""Acompaña detector-only pipeline (single class: banknote box).

Stages are independent and communicate through files under ``--work``:

    prep    locate the raw billetes_det_v2 payload, collapse every label to
            class 0, add exact 90/180/270 degree training copies, verify the
            rotated boxes against the rotated pixels, write data.yaml.
    train   train yolo26n.pt (fallback: yolo11n.pt) on the prepared dataset.
    eval    val/test mAP plus instance-level recall on vertical, small and
            rotated test subsets.
    export  ONNX opset 17 with fixed 640x640 input; verify shapes with ONNX
            Runtime and compare one image against the PyTorch checkpoint.
    package copy deliverables into ``work/artifacts`` and remove the large
            temporary dataset/run directories.

The same file is embedded verbatim in the Kaggle notebook and can be run
locally for smoke tests.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import shutil
import sys
import time
import zipfile
from pathlib import Path
from typing import Iterable, Sequence

import cv2
import numpy as np

ANGLES = (90, 180, 270)
ROT_FLAGS = {
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}
SPLITS = ("train", "val", "test")
IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
CLASS_NAMES = {0: "billete"}
DEFAULT_WORK = Path("/kaggle/working") if Path("/kaggle/working").is_dir() else Path("work")
RUN_NAME = "detector_1cls"


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------
def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def jdump(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def list_images(directory: Path) -> list[Path]:
    return sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS)


def read_labels(path: Path) -> list[tuple[int, float, float, float, float]]:
    if not path.exists():
        return []
    boxes: list[tuple[int, float, float, float, float]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 5:
            raise ValueError(f"{path}:{line_number}: expected 5 YOLO fields, got {len(parts)}")
        cls = int(float(parts[0]))
        cx, cy, width, height = (float(v) for v in parts[1:])
        if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < width <= 1.0 and 0.0 < height <= 1.0):
            raise ValueError(f"{path}:{line_number}: box outside [0,1]: {parts[1:]}")
        boxes.append((cls, cx, cy, width, height))
    return boxes


def write_labels(path: Path, boxes: Iterable[tuple[int, float, float, float, float]]) -> int:
    lines = []
    for _cls, cx, cy, width, height in boxes:
        lines.append(f"0 {cx:.8f} {cy:.8f} {width:.8f} {height:.8f}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8")
    return len(lines)


def rotate_box(
    box: tuple[int, float, float, float, float], angle: int
) -> tuple[int, float, float, float, float]:
    """Rotate one normalized YOLO box by an exact multiple of 90 degrees.

    Angle convention matches ``cv2.rotate``:
      90  = clockwise, 270 = counter-clockwise, 180 = upside down.
    The class id is preserved; the caller collapses it to 0.
    """
    cls, cx, cy, width, height = box
    if angle == 90:
        return (cls, 1.0 - cy, cx, height, width)
    if angle == 180:
        return (cls, 1.0 - cx, 1.0 - cy, width, height)
    if angle == 270:
        return (cls, cy, 1.0 - cx, height, width)
    if angle == 0:
        return box
    raise ValueError(f"unsupported rotation: {angle}")


def rotate_image(image: np.ndarray, angle: int) -> np.ndarray:
    if angle == 0:
        return image
    return cv2.rotate(image, ROT_FLAGS[angle])


def box_area(box: tuple[int, float, float, float, float]) -> float:
    return float(box[3] * box[4])


def is_vertical(box: tuple[int, float, float, float, float]) -> bool:
    return float(box[4]) > float(box[3])


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU between xyxy arrays, shape (len(a), len(b)); normalized or pixels."""
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)), dtype=np.float64)
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    ix1 = np.maximum(a[:, None, 0], b[None, :, 0])
    iy1 = np.maximum(a[:, None, 1], b[None, :, 1])
    ix2 = np.minimum(a[:, None, 2], b[None, :, 2])
    iy2 = np.minimum(a[:, None, 3], b[None, :, 3])
    iw = np.clip(ix2 - ix1, 0.0, None)
    ih = np.clip(iy2 - iy1, 0.0, None)
    inter = iw * ih
    area_a = np.clip(a[:, 2] - a[:, 0], 0.0, None) * np.clip(a[:, 3] - a[:, 1], 0.0, None)
    area_b = np.clip(b[:, 2] - b[:, 0], 0.0, None) * np.clip(b[:, 3] - b[:, 1], 0.0, None)
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / union, 0.0)


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total <= 0:
        return (0.0, 0.0)
    p = successes / total
    denominator = 1.0 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))


# ---------------------------------------------------------------------------
# Raw dataset discovery / extraction
# ---------------------------------------------------------------------------
def is_dataset_root(path: Path) -> bool:
    return (path / "images" / "train").is_dir() and (path / "labels" / "train").is_dir()


def find_dataset_root(base: Path) -> Path | None:
    if is_dataset_root(base):
        return base
    for data_yaml in sorted(base.rglob("data.yaml")):
        if is_dataset_root(data_yaml.parent):
            return data_yaml.parent
    for images_dir in sorted(base.rglob("images")):
        if (images_dir / "train").is_dir() and (images_dir.parent / "labels" / "train").is_dir():
            return images_dir.parent
    return None


def find_raw(work: Path, raw_arg: str | None) -> Path:
    if raw_arg:
        candidate = Path(raw_arg).expanduser().resolve()
        root = find_dataset_root(candidate)
        if root is None:
            raise SystemExit(f"--raw {candidate} does not contain images/train and labels/train")
        return root

    extracted = work / "raw" / "billetes_det_v2"
    if is_dataset_root(extracted):
        log(f"reusing extracted dataset: {extracted}")
        return extracted

    input_root = Path("/kaggle/input")
    if input_root.is_dir():
        payloads = sorted(input_root.rglob("billetes_det_v2.zip.bin")) + sorted(
            input_root.rglob("billetes_det_v2.zip")
        )
        if payloads:
            payload = payloads[0]
            extracted.parent.mkdir(parents=True, exist_ok=True)
            log(f"extracting {payload} ({payload.stat().st_size / 1e9:.2f} GB) -> {extracted}")
            started = time.time()
            with zipfile.ZipFile(payload) as archive:
                archive.extractall(extracted)
            log(f"extracted in {time.time() - started:.1f}s")
            root = find_dataset_root(extracted)
            if root is None:
                raise SystemExit(f"payload extracted but no dataset root under {extracted}")
            return root
        root = find_dataset_root(input_root)
        if root is not None:
            log(f"using mounted dataset: {root}")
            return root

    root = find_dataset_root(work)
    if root is not None:
        log(f"using dataset under work dir: {root}")
        return root
    raise SystemExit(
        "raw dataset not found. Expected a billetes_det_v2.zip.bin under /kaggle/input "
        "or pass --raw <dir with images/train and labels/train>."
    )


# ---------------------------------------------------------------------------
# Rotation self-test
# ---------------------------------------------------------------------------
def _pixel_box(
    box: tuple[int, float, float, float, float], width: int, height: int
) -> tuple[int, int, int, int]:
    _cls, cx, cy, bw, bh = box
    x1 = int(round((cx - bw / 2.0) * width))
    y1 = int(round((cy - bh / 2.0) * height))
    x2 = int(round((cx + bw / 2.0) * width))
    y2 = int(round((cy + bh / 2.0) * height))
    x1 = max(0, min(width - 1, x1))
    y1 = max(0, min(height - 1, y1))
    x2 = max(x1 + 1, min(width, x2))
    y2 = max(y1 + 1, min(height, y2))
    return x1, y1, x2, y2


def synthetic_rotation_test() -> list[dict]:
    """A filled rectangle must land exactly inside the transformed box."""
    results = []
    for index, angle in enumerate(ANGLES):
        height, width = 480, 640
        image = np.zeros((height, width, 3), dtype=np.uint8)
        x1, y1 = 40 + 17 * index, 30 + 11 * index
        x2, y2 = x1 + 190, y1 + 120
        image[y1:y2, x1:x2] = 255
        box = (0, (x1 + x2) / 2 / width, (y1 + y2) / 2 / height, (x2 - x1) / width, (y2 - y1) / height)
        rotated = rotate_image(image, angle)
        new_height, new_width = rotated.shape[:2]
        new_box = rotate_box(box, angle)
        predicted = _pixel_box(new_box, new_width, new_height)
        ys, xs = np.where(rotated[..., 0] > 0)
        actual = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        deviation = max(abs(a - b) for a, b in zip(predicted, actual))
        results.append(
            {
                "angle": angle,
                "input_shape": [height, width],
                "output_shape": [new_height, new_width],
                "predicted_px": list(predicted),
                "actual_px": list(actual),
                "max_deviation_px": deviation,
                "pass": deviation <= 1,
            }
        )
        if deviation > 1:
            raise SystemExit(f"synthetic rotation test failed at {angle} deg: {predicted} vs {actual}")
    return results


def _crop_diff(
    source: np.ndarray,
    rotated: np.ndarray,
    box: tuple[int, float, float, float, float],
    new_box: tuple[int, float, float, float, float],
    angle: int,
) -> tuple[float, int]:
    old_height, old_width = source.shape[:2]
    new_height, new_width = rotated.shape[:2]
    x1, y1, x2, y2 = _pixel_box(box, old_width, old_height)
    nx1, ny1, nx2, ny2 = _pixel_box(new_box, new_width, new_height)
    old_crop = source[y1:y2, x1:x2]
    new_crop = rotated[ny1:ny2, nx1:nx2]
    expected = rotate_image(old_crop, angle)
    common_h = min(expected.shape[0], new_crop.shape[0])
    common_w = min(expected.shape[1], new_crop.shape[1])
    if common_h < 8 or common_w < 8:
        return (0.0, 0)
    margin_h = max(1, int(common_h * 0.08))
    margin_w = max(1, int(common_w * 0.08))
    left = expected[:common_h, :common_w][margin_h : common_h - margin_h, margin_w : common_w - margin_w]
    right = new_crop[:common_h, :common_w][margin_h : common_h - margin_h, margin_w : common_w - margin_w]
    if left.size == 0 or right.size == 0:
        return (0.0, 0)
    left_small = cv2.resize(left, (96, 96), interpolation=cv2.INTER_AREA).astype(np.int16)
    right_small = cv2.resize(right, (96, 96), interpolation=cv2.INTER_AREA).astype(np.int16)
    return (float(np.mean(np.abs(left_small - right_small))), int(left_small.size))


def real_rotation_check(
    raw_root: Path, work: Path, samples: int = 24, seed: int = 42
) -> dict:
    images = list_images(raw_root / "images" / "train")
    if not images:
        raise SystemExit(f"no training images under {raw_root}")
    rng = random.Random(seed)
    chosen = rng.sample(images, min(samples, len(images)))
    diffs: list[float] = []
    area_errors: list[float] = []
    montage_tiles: list[np.ndarray] = []
    records: list[dict] = []

    for image_path in chosen:
        image = cv2.imread(str(image_path))
        if image is None:
            raise SystemExit(f"cannot read {image_path}")
        boxes = read_labels(raw_root / "labels" / "train" / f"{image_path.stem}.txt")
        if not boxes:
            continue
        for angle in ANGLES:
            rotated = rotate_image(image, angle)
            new_boxes = [rotate_box(box, angle) for box in boxes]
            for box, new_box in zip(boxes, new_boxes):
                diff, _ = _crop_diff(image, rotated, box, new_box, angle)
                diffs.append(diff)
                area_errors.append(abs(box_area(box) - box_area(new_box)))
            if len(montage_tiles) < 12 and angle == 90:
                tile = rotated.copy()
                height, width = tile.shape[:2]
                for _cls, cx, cy, bw, bh in new_boxes:
                    px1, py1, px2, py2 = _pixel_box((0, cx, cy, bw, bh), width, height)
                    cv2.rectangle(tile, (px1, py1), (px2, py2), (0, 255, 0), 3)
                scale = 320.0 / max(tile.shape[:2])
                tile = cv2.resize(tile, (int(tile.shape[1] * scale), int(tile.shape[0] * scale)))
                canvas = np.full((320, 320, 3), 114, dtype=np.uint8)
                top = (320 - tile.shape[0]) // 2
                left = (320 - tile.shape[1]) // 2
                canvas[top : top + tile.shape[0], left : left + tile.shape[1]] = tile
                montage_tiles.append(canvas)
    if not diffs:
        raise SystemExit("rotation check found no labelled training images")

    max_diff = max(diffs)
    mean_diff = float(np.mean(diffs))
    max_area_error = max(area_errors)
    passed = max_diff <= 8.0 and max_area_error <= 1e-6

    qa_dir = work / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    if montage_tiles:
        rows = []
        for start in range(0, len(montage_tiles), 4):
            row = montage_tiles[start : start + 4]
            while len(row) < 4:
                row.append(np.full((320, 320, 3), 114, dtype=np.uint8))
            rows.append(np.hstack(row))
        cv2.imwrite(str(qa_dir / "rotation_check.jpg"), np.vstack(rows))

    result = {
        "samples": len(chosen),
        "angles": list(ANGLES),
        "crop_pairs": len(diffs),
        "mean_crop_abs_diff": mean_diff,
        "max_crop_abs_diff": max_diff,
        "max_area_error": max_area_error,
        "tolerance": 8.0,
        "pass": passed,
        "qa_image": str(qa_dir / "rotation_check.jpg"),
        "records": records,
    }
    if not passed:
        raise SystemExit(f"rotation self-test failed: {result}")
    return result


# ---------------------------------------------------------------------------
# Prep stage
# ---------------------------------------------------------------------------
def build_split(
    raw_root: Path,
    output_root: Path,
    split: str,
    angles: Sequence[int],
    seed: int,
    limit: int | None,
) -> dict:
    source_images = raw_root / "images" / split
    source_labels = raw_root / "labels" / split
    target_images = output_root / "images" / split
    target_labels = output_root / "labels" / split
    target_images.mkdir(parents=True, exist_ok=True)
    target_labels.mkdir(parents=True, exist_ok=True)

    images = list_images(source_images)
    if limit:
        images = images[:limit]
    if not images:
        raise SystemExit(f"no images in {source_images}")

    rng = random.Random(seed + SPLITS.index(split))
    indices = list(range(len(images)))
    rng.shuffle(indices)
    angle_for: dict[int, int] = {}
    if split == "train" and angles:
        for position, index in enumerate(indices):
            angle_for[index] = int(angles[position % len(angles)])

    instance_count = 0
    rotated_count = 0
    angle_counts = {angle: 0 for angle in angles}
    vertical_instances = 0
    small_instances = 0
    started = time.time()

    for index, image_path in enumerate(images):
        label_path = source_labels / f"{image_path.stem}.txt"
        boxes = read_labels(label_path)
        instance_count += len(boxes)
        vertical_instances += sum(1 for box in boxes if is_vertical(box))
        small_instances += sum(1 for box in boxes if box_area(box) < 0.10)

        shutil.copy2(image_path, target_images / image_path.name)
        write_labels(target_labels / f"{image_path.stem}.txt", boxes)

        angle = angle_for.get(index)
        if angle:
            image = cv2.imread(str(image_path))
            if image is None:
                raise SystemExit(f"cannot read {image_path}")
            rotated = rotate_image(image, angle)
            stem = f"{image_path.stem}__rot{angle:03d}"
            suffix = ".jpg" if image_path.suffix.lower() not in {".png", ".bmp", ".webp"} else ".png"
            ok = cv2.imwrite(
                str(target_images / f"{stem}{suffix}"),
                rotated,
                [cv2.IMWRITE_JPEG_QUALITY, 95] if suffix == ".jpg" else [],
            )
            if not ok:
                raise SystemExit(f"cannot write rotated image for {image_path}")
            write_labels(target_labels / f"{stem}.txt", [rotate_box(box, angle) for box in boxes])
            rotated_count += 1
            angle_counts[angle] += 1

        if (index + 1) % 1000 == 0:
            log(f"  {split}: {index + 1}/{len(images)} images, {rotated_count} rotated")

    elapsed = time.time() - started
    log(
        f"{split}: {len(images)} images, {instance_count} instances, "
        f"{rotated_count} rotated, {elapsed:.1f}s"
    )
    return {
        "split": split,
        "images": len(images),
        "instances": instance_count,
        "rotated_images": rotated_count,
        "angle_counts": {str(k): v for k, v in angle_counts.items()},
        "vertical_instances": vertical_instances,
        "small_instances": small_instances,
        "elapsed_seconds": round(elapsed, 1),
    }


def write_data_yaml(dataset_root: Path) -> Path:
    data_yaml = dataset_root / "data.yaml"
    data_yaml.write_text(
        "\n".join(
            [
                f"path: {dataset_root.resolve()}",
                "train: images/train",
                "val: images/val",
                "test: images/test",
                "names:",
                "  0: billete",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return data_yaml


def prep_stage(args: argparse.Namespace) -> None:
    work = args.work
    work.mkdir(parents=True, exist_ok=True)
    dataset_root = work / "det_dataset"
    marker = dataset_root / ".complete"

    if marker.exists() and not args.rebuild:
        log(f"prepared dataset already exists at {dataset_root}; use --rebuild to recreate")
        return

    raw_root = find_raw(work, args.raw)
    log(f"raw dataset root: {raw_root}")
    log("running synthetic and real rotation checks before building the dataset")
    synthetic = synthetic_rotation_test()
    real = real_rotation_check(
        raw_root, work, samples=args.self_test_samples, seed=args.seed
    )
    rotation_report = {"synthetic": synthetic, "real": real, "pass": real["pass"]}
    jdump(work / "rotation_self_test.json", rotation_report)
    log(
        f"rotation check passed: {real['crop_pairs']} crop pairs, "
        f"max mean-abs diff {real['max_crop_abs_diff']:.3f}"
    )

    if dataset_root.exists():
        log(f"removing previous {dataset_root}")
        shutil.rmtree(dataset_root)
    for split in SPLITS:
        (dataset_root / "images" / split).mkdir(parents=True, exist_ok=True)
        (dataset_root / "labels" / split).mkdir(parents=True, exist_ok=True)

    limits = {"train": args.limit_train, "val": args.limit_val, "test": args.limit_test}
    angles = tuple(int(value) for value in args.rotations.split(",") if value.strip())
    for angle in angles:
        if angle not in ANGLES:
            raise SystemExit(f"unsupported rotation angle: {angle}")
    split_stats = []
    for split in SPLITS:
        split_stats.append(
            build_split(
                raw_root,
                dataset_root,
                split,
                angles if split == "train" else (),
                args.seed,
                limits[split],
            )
        )

    data_yaml = write_data_yaml(dataset_root)
    marker.write_text(json.dumps({"created_at": time.time()}) + "\n", encoding="utf-8")
    total_bytes = sum(p.stat().st_size for p in dataset_root.rglob("*") if p.is_file())
    stats = {
        "raw_root": str(raw_root),
        "dataset_root": str(dataset_root),
        "data_yaml": str(data_yaml),
        "classes": {"0": "billete"},
        "rotations": list(angles),
        "seed": args.seed,
        "limits": limits,
        "splits": split_stats,
        "total_images": sum(item["images"] + item["rotated_images"] for item in split_stats),
        "total_instances": sum(item["instances"] for item in split_stats),
        "dataset_bytes": total_bytes,
        "dataset_gib": round(total_bytes / 2**30, 3),
        "rotation_self_test": rotation_report,
    }
    jdump(work / "prep_stats.json", stats)
    log(json.dumps({k: stats[k] for k in ("total_images", "total_instances", "dataset_gib")}, indent=2))
    log(f"data.yaml written to {data_yaml}")


# ---------------------------------------------------------------------------
# Train stage
# ---------------------------------------------------------------------------
def collect_train_meta(work: Path) -> dict:
    run_dir = work / "runs" / RUN_NAME
    meta: dict = {"run_dir": str(run_dir)}
    results_csv = run_dir / "results.csv"
    if results_csv.exists():
        with results_csv.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        if rows:
            cleaned = [{k.strip(): v.strip() for k, v in row.items()} for row in rows]
            meta["epochs_completed"] = len(cleaned)
            meta["last_row"] = cleaned[-1]
            if "fitness" in cleaned[0] and any(row.get("fitness") for row in cleaned):
                best = max(cleaned, key=lambda row: float(row.get("fitness") or "nan"))
                meta["best_metric"] = "fitness"
            else:
                best = max(
                    cleaned,
                    key=lambda row: float(row.get("metrics/mAP50-95(B)") or "nan"),
                )
                meta["best_metric"] = "metrics/mAP50-95(B)"
            meta["best_row"] = best
            meta["best_epoch"] = best.get("epoch")
            meta["best_metric_value"] = float(best.get(meta["best_metric"]) or "nan")
    args_yaml = run_dir / "args.yaml"
    if args_yaml.exists():
        try:
            import yaml

            meta["args"] = yaml.safe_load(args_yaml.read_text(encoding="utf-8"))
        except Exception as exc:  # pragma: no cover - diagnostic only
            meta["args_yaml_error"] = repr(exc)
    weights = run_dir / "weights"
    for name in ("best.pt", "last.pt"):
        path = weights / name
        if path.exists():
            meta[f"{name}_bytes"] = path.stat().st_size
            meta[f"{name}_sha256"] = sha256(path)
    return meta


def train_stage(args: argparse.Namespace) -> None:
    from ultralytics import YOLO
    import torch
    import ultralytics
    from ultralytics.cfg import DEFAULT_CFG_DICT

    data_yaml = args.work / "det_dataset" / "data.yaml"
    if not data_yaml.exists():
        raise SystemExit(f"missing {data_yaml}; run prep first")
    if str(args.device) != "cpu" and not torch.cuda.is_available():
        raise SystemExit("CUDA is not available; Kaggle GPU was expected (use --device cpu for a local smoke test)")
    device_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"
    log(
        f"torch={torch.__version__} cuda={torch.version.cuda} "
        f"device={device_name} ultralytics={ultralytics.__version__}"
    )

    requested = args.model
    model_name = requested
    try:
        log(f"loading base model {requested}")
        model = YOLO(requested)
    except Exception as exc:
        model_name = "yolo11n.pt"
        log(f"could not load {requested} ({exc!r}); falling back to {model_name}")
        model = YOLO(model_name)

    train_kwargs = dict(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=args.workers,
        seed=args.seed,
        deterministic=True,
        patience=args.patience,
        optimizer="auto",
        cos_lr=True,
        close_mosaic=args.close_mosaic,
        cache=False,
        project=str(args.work / "runs"),
        name=RUN_NAME,
        exist_ok=True,
        plots=True,
        verbose=True,
        val=True,
        save=True,
        amp=True,
    )
    if "time" in DEFAULT_CFG_DICT:
        log(
            "Ultralytics supports `time`, but it re-estimates the epoch count and would "
            f"override --epochs; using a wall-clock callback instead (max_hours={args.max_hours})"
        )
    else:
        log("this Ultralytics build has no `time` argument; using a wall-clock callback")

    started = time.time()
    stop_state = {"reason": None}

    def wall_clock_guard(trainer) -> None:
        elapsed_hours = (time.time() - started) / 3600.0
        if args.max_hours and elapsed_hours >= args.max_hours and trainer.epoch + 1 < trainer.epochs:
            stop_state["reason"] = f"wall-clock limit {args.max_hours}h reached at epoch {trainer.epoch + 1}"
            trainer.stop = True
            log(stop_state["reason"])

    model.add_callback("on_train_epoch_end", wall_clock_guard)
    model.train(**train_kwargs)
    elapsed = time.time() - started
    run_dir = Path(model.trainer.save_dir)
    best = run_dir / "weights" / "best.pt"
    if not best.exists():
        raise SystemExit(f"training finished without best.pt under {run_dir}")
    log(f"training finished in {elapsed / 60:.1f} min; best={best}")

    meta = collect_train_meta(args.work)
    meta.update(
        {
            "requested_model": requested,
            "model_used": model_name,
            "fallback_used": model_name != requested,
            "requested_epochs": args.epochs,
            "imgsz": args.imgsz,
            "batch": args.batch,
            "seed": args.seed,
            "device": args.device,
            "workers": args.workers,
            "patience": args.patience,
            "close_mosaic": args.close_mosaic,
            "max_hours": args.max_hours,
            "stop_reason": stop_state["reason"],
            "train_seconds": round(elapsed, 1),
            "train_minutes": round(elapsed / 60, 2),
            "gpu": device_name,
            "torch": torch.__version__,
            "ultralytics": ultralytics.__version__,
            "best_pt": str(best),
        }
    )
    jdump(args.work / "train_meta.json", meta)
    log(json.dumps({k: meta.get(k) for k in ("model_used", "epochs_completed", "train_minutes")}, indent=2))


# ---------------------------------------------------------------------------
# Eval stage
# ---------------------------------------------------------------------------
def make_rotated_split(work: Path, split: str, angle: int) -> Path:
    root = work / "eval_rot" / f"{split}_rot{angle:03d}"
    marker = root / ".complete"
    if marker.exists():
        return root
    source_images = work / "det_dataset" / "images" / split
    source_labels = work / "det_dataset" / "labels" / split
    images = list_images(source_images)
    if not images:
        raise SystemExit(f"no images in {source_images}")
    (root / "images").mkdir(parents=True, exist_ok=True)
    (root / "labels").mkdir(parents=True, exist_ok=True)
    for index, path in enumerate(images):
        image = cv2.imread(str(path))
        if image is None:
            raise SystemExit(f"cannot read {path}")
        rotated = rotate_image(image, angle)
        cv2.imwrite(str(root / "images" / path.name), rotated, [cv2.IMWRITE_JPEG_QUALITY, 95])
        boxes = read_labels(source_labels / f"{path.stem}.txt")
        write_labels(root / "labels" / f"{path.stem}.txt", [rotate_box(box, angle) for box in boxes])
        if (index + 1) % 1000 == 0:
            log(f"  rotated {split} {angle} deg: {index + 1}/{len(images)}")
    (root / "data.yaml").write_text(
        "\n".join(
            [
                f"path: {root.resolve()}",
                "train: images",
                "val: images",
                "test: images",
                "names:",
                "  0: billete",
                "",
            ]
        ),
        encoding="utf-8",
    )
    marker.write_text(json.dumps({"angle": angle, "split": split}) + "\n", encoding="utf-8")
    return root


def extract_metrics(result) -> dict:
    box = result.box
    names = result.names
    return {
        "class_names": [names[i] for i in sorted(names)],
        "map50_95": float(box.map),
        "map50": float(box.map50),
        "precision_best_f1": float(box.mp),
        "recall_best_f1": float(box.mr),
        "per_class_map50_95": {
            names[i]: float(value) for i, value in enumerate(np.atleast_1d(box.maps))
        },
        "per_class_ap50": {
            names[i]: float(value) for i, value in enumerate(np.atleast_1d(box.ap50))
        },
        "speed_ms_per_image": {key: float(value) for key, value in result.speed.items()},
        "save_dir": str(result.save_dir),
        "confusion_matrix": np.asarray(result.confusion_matrix.matrix).tolist(),
        "confusion_matrix_names": list(result.confusion_matrix.names),
    }


def predict_set(model, images: list[Path], args: argparse.Namespace) -> dict[str, np.ndarray]:
    """Return {stem: xyxy confidence} in original pixel coordinates."""
    predictions: dict[str, np.ndarray] = {}
    started = time.time()
    stream = model.predict(
        source=[str(path) for path in images],
        stream=True,
        conf=args.conf,
        iou=args.iou,
        max_det=args.max_det,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        verbose=False,
    )
    for index, result in enumerate(stream):
        stem = Path(result.path).stem
        boxes = result.boxes
        if boxes is None or len(boxes) == 0:
            predictions[stem] = np.zeros((0, 5), dtype=np.float64)
        else:
            xyxy = boxes.xyxy.detach().cpu().numpy().astype(np.float64)
            conf = boxes.conf.detach().cpu().numpy().astype(np.float64)
            predictions[stem] = np.concatenate([xyxy, conf[:, None]], axis=1)
        if (index + 1) % 1000 == 0:
            log(f"  predicted {index + 1}/{len(images)}")
    log(f"  predictions for {len(images)} images in {time.time() - started:.1f}s")
    return predictions


def match_image(
    predictions: np.ndarray,
    gt_boxes: list[tuple[int, float, float, float, float]],
    width: int,
    height: int,
    iou_threshold: float,
) -> tuple[list[tuple[int, int, float]], set[int], set[int]]:
    """Greedy IoU matching independent of confidence.

    Returns matched (pred_index, gt_index, iou) pairs plus unmatched sets.
    Confidence filtering happens later so one matching pass serves every
    operating point.
    """
    gt_xyxy = np.array(
        [
            [
                (cx - bw / 2.0) * width,
                (cy - bh / 2.0) * height,
                (cx + bw / 2.0) * width,
                (cy + bh / 2.0) * height,
            ]
            for _cls, cx, cy, bw, bh in gt_boxes
        ],
        dtype=np.float64,
    )
    pred_xyxy = predictions[:, :4] if len(predictions) else np.zeros((0, 4), dtype=np.float64)
    ious = iou_matrix(pred_xyxy, gt_xyxy)
    pairs: list[tuple[int, int, float]] = []
    matched_pred: set[int] = set()
    matched_gt: set[int] = set()
    if ious.size:
        order = np.argsort(ious, axis=None)[::-1]
        for flat in order:
            pred_index, gt_index = np.unravel_index(int(flat), ious.shape)
            value = float(ious[pred_index, gt_index])
            if value < iou_threshold:
                break
            if pred_index in matched_pred or gt_index in matched_gt:
                continue
            matched_pred.add(int(pred_index))
            matched_gt.add(int(gt_index))
            pairs.append((int(pred_index), int(gt_index), value))
    return pairs, matched_pred, matched_gt


def subset_stats(
    predictions: dict[str, np.ndarray],
    labels: dict[str, list[tuple[int, float, float, float, float]]],
    shapes: dict[str, tuple[int, int]],
    thresholds: Sequence[float],
    iou_threshold: float,
) -> dict:
    """Aggregate per-instance recall and per-image recall for one eval set."""
    per_image = {}
    for stem, gt_boxes in labels.items():
        width, height = shapes[stem]
        pairs, matched_pred, matched_gt = match_image(
            predictions[stem], gt_boxes, width, height, iou_threshold
        )
        per_image[stem] = {
            "gt": gt_boxes,
            "pred": predictions[stem],
            "pairs": pairs,
            "matched_pred": matched_pred,
            "matched_gt": matched_gt,
        }

    def tag(box: tuple[int, float, float, float, float]) -> str:
        vertical = is_vertical(box)
        area = box_area(box)
        if area < 0.10:
            size = "small"
        elif area < 0.25:
            size = "medium"
        else:
            size = "large"
        return f"{'vertical' if vertical else 'horizontal'}_{size}"

    def aggregate(selector) -> dict:
        gt_total = 0
        tp = 0
        images_with_gt = 0
        images_all = 0
        images_any = 0
        gt_indices_by_image = {}
        for stem, data in per_image.items():
            indices = [index for index, box in enumerate(data["gt"]) if selector(box)]
            if not indices:
                continue
            images_with_gt += 1
            gt_indices_by_image[stem] = indices
            matching = {gt_index for _p, gt_index, _v in data["pairs"]}
            matched_count = sum(1 for index in indices if index in matching)
            gt_total += len(indices)
            tp += matched_count
            if matched_count == len(indices):
                images_all += 1
            if matched_count > 0:
                images_any += 1
        recall = tp / gt_total if gt_total else 0.0
        result = {
            "n_gt": gt_total,
            "images_with_gt": images_with_gt,
            "tp_iou50_any_conf": tp,
            "fn_iou50_any_conf": gt_total - tp,
            "recall_iou50_any_conf": round(recall, 6),
            "images_all_gt_detected_iou50_any_conf": images_all,
            "images_any_gt_detected_iou50_any_conf": images_any,
        }
        for threshold in thresholds:
            key = f"{threshold:.2f}"
            threshold_tp = 0
            all_conf = 0
            any_conf = 0
            for stem, indices in gt_indices_by_image.items():
                data = per_image[stem]
                matched = {
                    gt_index
                    for pred_index, gt_index, _value in data["pairs"]
                    if gt_index in indices and data["pred"][pred_index, 4] >= threshold
                }
                threshold_tp += len(matched)
                if len(matched) == len(indices):
                    all_conf += 1
                if matched:
                    any_conf += 1
            low_t, high_t = wilson_interval(threshold_tp, gt_total)
            result[f"tp_conf_{key}"] = threshold_tp
            result[f"recall_conf_{key}"] = round(threshold_tp / gt_total, 6) if gt_total else 0.0
            result[f"recall_ci95_conf_{key}"] = [round(low_t, 6), round(high_t, 6)]
            result[f"images_all_gt_detected_conf_{key}"] = all_conf
            result[f"images_any_gt_detected_conf_{key}"] = any_conf
        result["recall_ci95"] = result["recall_ci95_conf_0.25"]
        return result

    selectors = {
        "all": lambda box: True,
        "vertical": lambda box: is_vertical(box),
        "horizontal": lambda box: not is_vertical(box),
        "small": lambda box: box_area(box) < 0.10,
        "medium": lambda box: 0.10 <= box_area(box) < 0.25,
        "large": lambda box: box_area(box) >= 0.25,
        "vertical_small": lambda box: is_vertical(box) and box_area(box) < 0.10,
        "horizontal_small": lambda box: (not is_vertical(box)) and box_area(box) < 0.10,
    }
    output = {"subsets": {name: aggregate(selector) for name, selector in selectors.items()}}

    # Per-image recall: an image counts as fully detected only if every GT is
    # matched at conf >= 0.25; this is stricter than instance recall.
    per_image_output = {}
    for threshold in thresholds:
        key = f"{threshold:.2f}"
        total_images = 0
        all_images = 0
        any_images = 0
        for stem, data in per_image.items():
            if not data["gt"]:
                continue
            total_images += 1
            matched = {
                gt_index
                for pred_index, gt_index, _value in data["pairs"]
                if data["pred"][pred_index, 4] >= threshold
            }
            if len(matched) == len(data["gt"]):
                all_images += 1
            if matched:
                any_images += 1
        per_image_output[key] = {
            "images_with_gt": total_images,
            "images_all_gt_detected": all_images,
            "images_any_gt_detected": any_images,
            "image_recall_all": round(all_images / total_images, 6) if total_images else 0.0,
            "image_recall_any": round(any_images / total_images, 6) if total_images else 0.0,
        }
    output["per_image"] = per_image_output

    # Confusion counts for the single object class at each operating point.
    confusion = {}
    for threshold in thresholds:
        key = f"{threshold:.2f}"
        tp = fp = fn = 0
        for data in per_image.values():
            gt_total = len(data["gt"])
            matched = {
                gt_index
                for pred_index, gt_index, _value in data["pairs"]
                if data["pred"][pred_index, 4] >= threshold
            }
            pred_kept = {
                pred_index
                for pred_index, _gt_index, _value in data["pairs"]
                if data["pred"][pred_index, 4] >= threshold
            }
            all_pred_kept = int((data["pred"][:, 4] >= threshold).sum())
            tp += len(matched)
            fn += gt_total - len(matched)
            fp += all_pred_kept - len(pred_kept)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        confusion[key] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(precision, 6),
            "recall": round(recall, 6),
        }
    output["confusion"] = confusion
    output["by_orientation_size"] = {
        key: value
        for key, value in output["subsets"].items()
        if key.endswith("small") or key in {"vertical", "horizontal", "small", "medium", "large"}
    }
    return output


def eval_set(
    model,
    name: str,
    images_dir: Path,
    labels_dir: Path,
    args: argparse.Namespace,
) -> dict:
    images = list_images(images_dir)
    if not images:
        raise SystemExit(f"no eval images in {images_dir}")
    labels = {
        path.stem: read_labels(labels_dir / f"{path.stem}.txt") for path in images
    }
    predictions = predict_set(model, images, args)
    shapes = {}
    for path in images:
        image = cv2.imread(str(path))
        if image is None:
            raise SystemExit(f"cannot read {path}")
        shapes[path.stem] = (image.shape[1], image.shape[0])
    result = subset_stats(
        predictions,
        labels,
        shapes,
        thresholds=(0.25, 0.50, 0.90),
        iou_threshold=0.50,
    )
    result.update({"name": name, "images": len(images), "instances": sum(map(len, labels.values()))})
    log(f"evaluated {name}: {result['images']} images, {result['instances']} instances")
    return result


def eval_stage(args: argparse.Namespace) -> None:
    from ultralytics import YOLO

    work = args.work
    run_dir = work / "runs" / RUN_NAME
    best = run_dir / "weights" / "best.pt"
    if not best.exists():
        last = run_dir / "weights" / "last.pt"
        if last.exists():
            log(f"best.pt missing; using last.pt")
            best = last
        else:
            raise SystemExit(f"no checkpoint under {run_dir / 'weights'}")
    data_yaml = work / "det_dataset" / "data.yaml"
    if not data_yaml.exists():
        raise SystemExit(f"missing {data_yaml}")

    model = YOLO(str(best))
    val_results = {}
    for split in ("val", "test"):
        log(f"Ultralytics val on {split}")
        result = model.val(
            data=str(data_yaml),
            split=split,
            imgsz=args.imgsz,
            batch=args.batch,
            device=args.device,
            conf=0.001,
            iou=args.iou,
            plots=True,
            project=str(work / "eval"),
            name=split,
            exist_ok=True,
            verbose=True,
        )
        val_results[split] = extract_metrics(result)
        log(
            f"{split}: mAP50={val_results[split]['map50']:.4f} "
            f"mAP50-95={val_results[split]['map50_95']:.4f} "
            f"P={val_results[split]['precision_best_f1']:.4f} "
            f"R={val_results[split]['recall_best_f1']:.4f}"
        )

    rotated_results = {}
    for angle in (90, 270):
        root = make_rotated_split(work, "test", angle)
        log(f"Ultralytics val on rotated test {angle} deg")
        result = model.val(
            data=str(root / "data.yaml"),
            split="test",
            imgsz=args.imgsz,
            batch=args.batch,
            device=args.device,
            conf=0.001,
            iou=args.iou,
            plots=True,
            project=str(work / "eval_rot" / f"test_rot{angle:03d}"),
            name="val",
            exist_ok=True,
            verbose=True,
        )
        rotated_results[f"test_rot{angle:03d}"] = extract_metrics(result)
        log(
            f"test_rot{angle:03d}: mAP50={rotated_results[f'test_rot{angle:03d}']['map50']:.4f} "
            f"R={rotated_results[f'test_rot{angle:03d}']['recall_best_f1']:.4f}"
        )

    custom = {}
    # The four validations above can leave the CUDA caching allocator holding
    # most of the T4.  Release it and use a smaller batch for the prediction
    # pass; this is the exact OOM observed in the first Kaggle run.
    import gc

    import torch

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    args.batch = args.predict_batch
    log(f"custom prediction batch set to {args.batch}")
    custom["val"] = eval_set(
        model, "val", work / "det_dataset" / "images" / "val", work / "det_dataset" / "labels" / "val", args
    )
    custom["test"] = eval_set(
        model, "test", work / "det_dataset" / "images" / "test", work / "det_dataset" / "labels" / "test", args
    )
    for angle in (90, 270):
        root = work / "eval_rot" / f"test_rot{angle:03d}"
        custom[f"test_rot{angle:03d}"] = eval_set(
            model, f"test_rot{angle:03d}", root / "images", root / "labels", args
        )

    metrics = {
        "checkpoint": str(best),
        "ultralytics": getattr(__import__("ultralytics"), "__version__", None),
        "val": val_results["val"],
        "test": val_results["test"],
        "rotated": rotated_results,
        "operating_point_conf": args.conf,
        "iou_threshold": args.iou,
        "data_yaml": str(data_yaml),
    }
    jdump(work / "eval_metrics.json", metrics)
    jdump(
        work / "subset_recall.json",
        {
            "thresholds": [0.25, 0.50, 0.90],
            "iou_threshold": 0.50,
            "sets": custom,
        },
    )
    write_eval_tables(work / "eval_tables.md", metrics, custom)
    log("eval stage complete")


def write_eval_tables(path: Path, metrics: dict, custom: dict) -> None:
    lines = ["# Detector evaluation (single class)", ""]
    lines += [
        "| Set | mAP50-95 | mAP50 | Precision (best F1) | Recall (best F1) |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, values in (
        ("val", metrics["val"]),
        ("test", metrics["test"]),
        ("test rot90", metrics["rotated"]["test_rot090"]),
        ("test rot270", metrics["rotated"]["test_rot270"]),
    ):
        lines.append(
            f"| {name} | {values['map50_95']:.4f} | {values['map50']:.4f} | "
            f"{values['precision_best_f1']:.4f} | {values['recall_best_f1']:.4f} |"
        )
    lines += [
        "",
        "Instance-level recall with greedy IoU 0.5 matching. `R@0.25` is the",
        "standard operating point; `R@0.90` is the application's display threshold.",
        "",
        "| Set | Subset | n GT | TP@.25 | R@.25 | R@.50 | R@.90 | 95% CI (R@.25) |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for set_name, values in custom.items():
        for subset, item in values["subsets"].items():
            lines.append(
                f"| {set_name} | {subset} | {item['n_gt']} | {item['tp_conf_0.25']} | "
                f"{item['recall_conf_0.25']:.4f} | {item['recall_conf_0.50']:.4f} | "
                f"{item['recall_conf_0.90']:.4f} | "
                f"[{item['recall_ci95'][0]:.4f}, {item['recall_ci95'][1]:.4f}] |"
            )
    lines += [
        "",
        "TP/FP/FN at IoU 0.5 (single class; background is not counted as TN):",
        "",
        "| Set | conf | TP | FP | FN | Precision | Recall |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for set_name, values in custom.items():
        for conf, item in values["confusion"].items():
            lines.append(
                f"| {set_name} | {conf} | {item['tp']} | {item['fp']} | {item['fn']} | "
                f"{item['precision']:.4f} | {item['recall']:.4f} |"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Export stage
# ---------------------------------------------------------------------------
def inspect_onnx(path: Path, np_input: np.ndarray | None = None) -> dict:
    import onnxruntime as ort

    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    inputs = session.get_inputs()
    outputs = session.get_outputs()
    metadata = session.get_modelmeta()
    info = {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "inputs": [{"name": item.name, "shape": item.shape, "type": item.type} for item in inputs],
        "outputs": [{"name": item.name, "shape": item.shape, "type": item.type} for item in outputs],
        "producer": metadata.producer_name,
        "graph_name": metadata.graph_name,
        "custom_metadata": dict(metadata.custom_metadata_map),
    }
    if np_input is None:
        np_input = np.zeros((1, 3, 640, 640), dtype=np.float32)
    output = session.run(None, {inputs[0].name: np_input})[0]
    info["probe_input_shape"] = list(np_input.shape)
    info["probe_output_shape"] = list(output.shape)
    info["probe_output_finite"] = bool(np.isfinite(output).all())
    info["probe_output_max"] = float(np.max(output))
    if output.ndim == 3 and output.shape[0] == 1 and output.shape[2] == 6:
        confidences = output[0, :, 4]
        info["probe_detections_conf_025"] = int((confidences >= 0.25).sum())
        info["probe_detections_conf_090"] = int((confidences >= 0.90).sum())
    return info


def export_stage(args: argparse.Namespace) -> None:
    from ultralytics import YOLO

    work = args.work
    best = work / "runs" / RUN_NAME / "weights" / "best.pt"
    if not best.exists():
        raise SystemExit(f"missing {best}")
    out_dir = work / "artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)

    model = YOLO(str(best))
    attempts = []
    exported = None
    probe = np.zeros((1, 3, args.imgsz, args.imgsz), dtype=np.float32)
    for nms in (False, True):
        try:
            log(f"exporting ONNX (opset {args.opset}, nms={nms})")
            candidate = Path(
                str(
                    model.export(
                        format="onnx",
                        imgsz=args.imgsz,
                        opset=args.opset,
                        simplify=True,
                        dynamic=False,
                        nms=nms,
                    )
                )
            )
            info = inspect_onnx(candidate, probe)
            attempts.append({"nms": nms, "ok": True, "info": info})
            if (
                info["outputs"][0]["shape"] == [1, 300, 6]
                or exported is None
            ):
                exported = candidate
            if info["outputs"][0]["shape"] == [1, 300, 6]:
                break
        except Exception as exc:
            attempts.append({"nms": nms, "ok": False, "error": repr(exc)})
            log(f"export nms={nms} failed: {exc!r}")
    if exported is None:
        raise SystemExit(f"ONNX export failed: {attempts}")

    info = inspect_onnx(exported, probe)
    # One-image parity check against the PyTorch checkpoint.
    sample_image = None
    for candidate in sorted((work / "det_dataset" / "images" / "test").glob("*")):
        if candidate.suffix.lower() in IMG_EXTS:
            sample_image = candidate
            break
    parity = None
    if sample_image is not None:
        import onnxruntime as ort

        image = cv2.imread(str(sample_image))
        height, width = image.shape[:2]
        scale = min(args.imgsz / width, args.imgsz / height)
        resized = cv2.resize(image, (max(1, round(width * scale)), max(1, round(height * scale))))
        canvas = np.full((args.imgsz, args.imgsz, 3), 114, dtype=np.uint8)
        pad_x = (args.imgsz - resized.shape[1]) // 2
        pad_y = (args.imgsz - resized.shape[0]) // 2
        canvas[pad_y : pad_y + resized.shape[0], pad_x : pad_x + resized.shape[1]] = resized
        tensor = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        session = ort.InferenceSession(str(exported), providers=["CPUExecutionProvider"])
        onnx_output = session.run(None, {session.get_inputs()[0].name: np.ascontiguousarray(tensor)})[0]
        torch_result = model.predict(
            source=str(sample_image),
            conf=0.001,
            iou=args.iou,
            max_det=args.max_det,
            imgsz=args.imgsz,
            device=args.device,
            verbose=False,
        )[0]
        torch_conf = (
            torch_result.boxes.conf.detach().cpu().numpy() if torch_result.boxes is not None else np.zeros(0)
        )
        if onnx_output.ndim == 3 and onnx_output.shape[2] == 6:
            onnx_conf = onnx_output[0, :, 4]
            parity = {
                "torch_detections_conf_025": int((torch_conf >= 0.25).sum()),
                "onnx_detections_conf_025": int((onnx_conf >= 0.25).sum()),
                "torch_top_conf": float(torch_conf.max()) if len(torch_conf) else 0.0,
                "onnx_top_conf": float(onnx_conf.max()) if len(onnx_conf) else 0.0,
            }
        else:
            parity = {
                "note": "raw output layout; parity only on top confidence",
                "torch_top_conf": float(torch_conf.max()) if len(torch_conf) else 0.0,
                "onnx_output_shape": list(onnx_output.shape),
            }

    target_onnx = out_dir / "billetes_detector.onnx"
    shutil.copy2(exported, target_onnx)
    shutil.copy2(best, out_dir / "best.pt")
    report = {
        "exported": str(exported),
        "target_onnx": str(target_onnx),
        "info": info,
        "attempts": attempts,
        "parity": parity,
        "opset": args.opset,
        "imgsz": args.imgsz,
        "target_contract": {"input": [1, 3, 640, 640], "output": [1, 300, 6]},
        "contract_ok": info["inputs"][0]["shape"] == [1, 3, 640, 640]
        and info["outputs"][0]["shape"] == [1, 300, 6],
    }
    jdump(work / "onnx_check.json", report)
    log(json.dumps(report, indent=2)[:4000])


# ---------------------------------------------------------------------------
# Package stage
# ---------------------------------------------------------------------------
def package_stage(args: argparse.Namespace) -> None:
    work = args.work
    out_dir = work / "artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)
    run_dir = work / "runs" / RUN_NAME

    for name in (
        "subset_recall.json",
        "eval_tables.md",
        "onnx_check.json",
        "prep_stats.json",
        "rotation_self_test.json",
        "train_meta.json",
    ):
        source = work / name
        if source.exists():
            shutil.copy2(source, out_dir / name)
    if (work / "eval_metrics.json").exists():
        shutil.copy2(work / "eval_metrics.json", out_dir / "metrics.json")
    if not (out_dir / "train_meta.json").exists():
        jdump(out_dir / "train_meta.json", collect_train_meta(work))

    run_files = (
        "results.csv",
        "args.yaml",
        "results.png",
        "confusion_matrix.png",
        "confusion_matrix_normalized.png",
        "PR_curve.png",
        "F1_curve.png",
        "P_curve.png",
        "R_curve.png",
        "labels.jpg",
        "train_batch0.jpg",
        "val_batch0_labels.jpg",
        "val_batch0_pred.jpg",
    )
    for name in run_files:
        source = run_dir / name
        if source.exists():
            shutil.copy2(source, out_dir / name)

    for split in ("val", "test"):
        eval_dir = work / "eval" / split
        if eval_dir.is_dir():
            for source in eval_dir.glob("*.png"):
                shutil.copy2(source, out_dir / f"{split}_{source.name}")
    for angle in (90, 270):
        eval_dir = work / "eval_rot" / f"test_rot{angle:03d}" / "val"
        if eval_dir.is_dir():
            for source in eval_dir.glob("*.png"):
                shutil.copy2(source, out_dir / f"test_rot{angle:03d}_{source.name}")

    qa = work / "qa" / "rotation_check.jpg"
    if qa.exists():
        shutil.copy2(qa, out_dir / "rotation_check.jpg")

    # Rename the canonical deliverables if the export stage did not run.
    if not (out_dir / "billetes_detector.onnx").exists():
        for candidate in work.rglob("*.onnx"):
            shutil.copy2(candidate, out_dir / "billetes_detector.onnx")
            break
    if not (out_dir / "best.pt").exists():
        best = run_dir / "weights" / "best.pt"
        if best.exists():
            shutil.copy2(best, out_dir / "best.pt")

    files = []
    for path in sorted(out_dir.rglob("*")):
        if path.is_file():
            files.append(
                {"name": str(path.relative_to(out_dir)), "bytes": path.stat().st_size, "sha256": sha256(path)}
            )
    manifest = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "files": files,
        "total_bytes": sum(item["bytes"] for item in files),
        "deliverables": {
            "onnx": "billetes_detector.onnx",
            "weights": "best.pt",
            "report_tables": "eval_tables.md",
        },
    }
    jdump(out_dir / "MANIFEST.json", manifest)
    (out_dir / "README.md").write_text(
        "\n".join(
            [
                "# Acompaña detector artifacts",
                "",
                "Stage 1 of the two-stage pipeline: a single-class (`billete`) box",
                "detector. It does not classify denominations.",
                "",
                "| File | Purpose |",
                "|---|---|",
                "| `billetes_detector.onnx` | ONNX opset 17, input `[1,3,640,640]` |",
                "| `best.pt` | Ultralytics checkpoint |",
                "| `metrics.json` | mAP / precision / recall on val and test |",
                "| `subset_recall.json` | instance recall by orientation, size and rotation |",
                "| `eval_tables.md` | human-readable metrics tables |",
                "| `onnx_check.json` | exact ONNX input/output shapes and parity probe |",
                "| `train_meta.json` | training arguments, epochs and hashes |",
                "| `rotation_check.jpg` | visual QA of rotated boxes |",
                "| `MANIFEST.json` | sizes and SHA-256 of every file |",
                "",
            ]
        ),
        encoding="utf-8",
    )
    log(f"packaged {len(files)} files, {manifest['total_bytes'] / 1e6:.2f} MB")

    log("removing temporary dataset, runs and eval directories")
    for name in ("raw", "det_dataset", "runs", "eval", "eval_rot", "qa"):
        shutil.rmtree(work / name, ignore_errors=True)
    log("remaining files under work:")
    for path in sorted(work.rglob("*")):
        if path.is_file():
            log(f"  {path.relative_to(work)}  {path.stat().st_size / 1e6:.2f} MB")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    sub = parser.add_subparsers(dest="stage", required=True)

    prep = sub.add_parser("prep")
    prep.add_argument("--raw", default=None)
    prep.add_argument("--rotations", default="90,180,270")
    prep.add_argument("--seed", type=int, default=42)
    prep.add_argument("--limit-train", type=int, default=None)
    prep.add_argument("--limit-val", type=int, default=None)
    prep.add_argument("--limit-test", type=int, default=None)
    prep.add_argument("--self-test-samples", type=int, default=24)
    prep.add_argument("--rebuild", action="store_true")
    prep.set_defaults(func=prep_stage)

    train = sub.add_parser("train")
    train.add_argument("--model", default="yolo26n.pt")
    train.add_argument("--epochs", type=int, default=50)
    train.add_argument("--imgsz", type=int, default=640)
    train.add_argument("--batch", type=int, default=32)
    train.add_argument("--device", default="0")
    train.add_argument("--workers", type=int, default=4)
    train.add_argument("--seed", type=int, default=42)
    train.add_argument("--patience", type=int, default=15)
    train.add_argument("--close-mosaic", type=int, default=10)
    train.add_argument("--max-hours", type=float, default=2.8)
    train.set_defaults(func=train_stage)

    evaluate = sub.add_parser("eval")
    evaluate.add_argument("--imgsz", type=int, default=640)
    evaluate.add_argument("--batch", type=int, default=32)
    evaluate.add_argument("--predict-batch", type=int, default=8)
    evaluate.add_argument("--device", default="0")
    evaluate.add_argument("--conf", type=float, default=0.001)
    evaluate.add_argument("--iou", type=float, default=0.7)
    evaluate.add_argument("--max-det", type=int, default=300)
    evaluate.set_defaults(func=eval_stage)

    export = sub.add_parser("export")
    export.add_argument("--imgsz", type=int, default=640)
    export.add_argument("--opset", type=int, default=17)
    export.add_argument("--device", default="0")
    export.add_argument("--iou", type=float, default=0.7)
    export.add_argument("--max-det", type=int, default=300)
    export.set_defaults(func=export_stage)

    package = sub.add_parser("package")
    package.set_defaults(func=package_stage)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.work = args.work.expanduser().resolve()
    args.work.mkdir(parents=True, exist_ok=True)
    log(f"stage={args.stage} work={args.work}")
    args.func(args)


if __name__ == "__main__":
    main()
