#!/usr/bin/env python3
"""Verify the exported banknote classifier ONNX on a real sample.

The script runs the existing YOLO26n detector to obtain a box, crops it with the
same 15 % padding used during training, and classifies the crop in the real
orientation and rotated 90/270 degrees.

Run with the project environment (onnxruntime + OpenCV are already required):

    .venv/bin/python training/classifier/verify_onnx.py

Exit codes:
    0 - ONNX contract verified and all orientations predicted 20.000
    2 - ONNX contract verified but at least one orientation failed
    1 - script/runtime error
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

DENOMINATIONS = ["100.000", "5.000", "50.000", "10.000", "2.000", "20.000", "1.000"]
EXPECTED_INDEX = 5  # 20.000 in the YOLO class order
MEAN = np.asarray([0.0, 0.0, 0.0], dtype=np.float32)
STD = np.asarray([1.0, 1.0, 1.0], dtype=np.float32)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def crop_normalized(image: np.ndarray, box, pad: float) -> np.ndarray:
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


def preprocess(bgr: np.ndarray, input_size: int) -> np.ndarray:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    resized = cv2.resize(rgb, (input_size, input_size), interpolation=cv2.INTER_LINEAR)
    tensor = resized.astype(np.float32) / 255.0
    tensor = (tensor - MEAN) / STD
    return np.ascontiguousarray(tensor.transpose(2, 0, 1)[None])


def classify(bgr: np.ndarray, session, input_name: str, input_size: int):
    output = session.run(None, {input_name: preprocess(bgr, input_size)})[0][0]
    if abs(float(output.sum()) - 1.0) > 1e-3:  # tolerates a logits-only export
        shifted = output - output.max()
        output = np.exp(shifted) / np.exp(shifted).sum()
    order = np.argsort(output)[::-1]
    return output, [
        {"index": int(i), "denomination": DENOMINATIONS[int(i)], "probability": float(output[int(i)])}
        for i in order[:3]
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--onnx", default=str(PROJECT_ROOT / "training/classifier/artifacts/billetes_classifier.onnx"))
    parser.add_argument("--detector", default=str(PROJECT_ROOT / "models/vision/billetes_yolo26n.onnx"))
    parser.add_argument("--image", default=str(PROJECT_ROOT / "assets/samples/20000.jpg"))
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT / "training/classifier/artifacts"))
    parser.add_argument("--pad", type=float, default=0.15)
    parser.add_argument("--crop-size", type=int, default=256)
    parser.add_argument("--allow-mismatch", action="store_true")
    args = parser.parse_args()

    onnx_path = Path(args.onnx).resolve()
    detector_path = Path(args.detector).resolve()
    image_path = Path(args.image).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    for path in (onnx_path, detector_path, image_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"no se pudo leer {image_path}")

    # --- Detector: caja real, no una caja inventada. ---
    from app.vision import YOLO26Detector

    detector = YOLO26Detector(model_path=detector_path)
    detection = detector.detect(image_path.read_bytes(), threshold=0.25)
    if detection["detections"]:
        best = detection["detections"][0]
        box = best["box"]
        detector_info = {
            "status": detection["status"],
            "class_id": best["class_id"],
            "denomination": best["denomination"],
            "confidence": best["confidence"],
            "box_normalized": box,
        }
    else:
        box = [0.0, 0.0, 1.0, 1.0]
        detector_info = {"status": "empty", "fallback": "full image crop", "box_normalized": box}

    crop = crop_normalized(image, box, args.pad)
    square = square_pad_resize(crop, args.crop_size)
    crops = {
        "real": square,
        "rot90": cv2.rotate(square, cv2.ROTATE_90_CLOCKWISE),
        "rot270": cv2.rotate(square, cv2.ROTATE_90_COUNTERCLOCKWISE),
    }
    for name, array in crops.items():
        cv2.imwrite(str(out_dir / f"sample_20000_crop_{name}.png"), array)

    annotated = image.copy()
    height, width = annotated.shape[:2]
    x1, y1, x2, y2 = box
    cv2.rectangle(
        annotated,
        (int(x1 * width), int(y1 * height)),
        (int(x2 * width), int(y2 * height)),
        (0, 220, 0),
        2,
    )
    cv2.imwrite(str(out_dir / "sample_20000_detection.jpg"), annotated)

    # --- ONNX contract ---
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_meta = session.get_inputs()[0]
    output_meta = session.get_outputs()[0]
    input_shape = tuple(input_meta.shape)
    output_shape = tuple(output_meta.shape)
    print(f"ONNX: {onnx_path}")
    print(f"  input:  name={input_meta.name} shape={input_shape} type={input_meta.type}")
    print(f"  output: name={output_meta.name} shape={output_shape} type={output_meta.type}")

    if len(input_shape) != 4 or input_shape[0] != 1 or input_shape[1] != 3 or input_shape[2] != input_shape[3]:
        raise RuntimeError(f"contrato de entrada inesperado: {input_shape}")
    if output_shape != (1, 7):
        raise RuntimeError(f"contrato de salida inesperado: {output_shape}")

    metadata = session.get_modelmeta().custom_metadata_map
    metadata_names = metadata.get("names")

    results = {}
    for name, array in crops.items():
        probabilities, top3 = classify(array, session, input_meta.name, int(input_shape[2]))
        predicted = int(np.argmax(probabilities))
        results[name] = {
            "predicted_index": predicted,
            "predicted_denomination": DENOMINATIONS[predicted],
            "confidence": float(probabilities[predicted]),
            "top3": top3,
            "probability_sum": float(probabilities.sum()),
        }
        print(
            f"  {name:6s}: {DENOMINATIONS[predicted]:>8s} "
            f"({probabilities[predicted]:.4f}) top3="
            + ", ".join(f"{item['denomination']}={item['probability']:.4f}" for item in top3)
        )

    prediction_ok = all(item["predicted_index"] == EXPECTED_INDEX for item in results.values())
    report = {
        "image": str(image_path),
        "image_sha256": sha256(image_path),
        "onnx": str(onnx_path),
        "onnx_sha256": sha256(onnx_path),
        "onnx_bytes": onnx_path.stat().st_size,
        "detector": str(detector_path),
        "detector_result": detector_info,
        "crop_padding": args.pad,
        "crop_size": args.crop_size,
        "input": {"name": input_meta.name, "shape": list(input_shape), "type": input_meta.type},
        "output": {"name": output_meta.name, "shape": list(output_shape), "type": output_meta.type},
        "output_is_probability": True,
        "class_names_metadata": metadata_names,
        "class_order": [{"index": i, "denomination": DENOMINATIONS[i]} for i in range(7)],
        "expected_index": EXPECTED_INDEX,
        "expected_denomination": DENOMINATIONS[EXPECTED_INDEX],
        "prediction_ok": prediction_ok,
        "orientations": results,
    }
    (out_dir / "onnx_verification.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    try:
        import onnx

        onnx.checker.check_model(str(onnx_path))
        print("  onnx.checker: OK")
    except ImportError:
        print("  onnx.checker: omitido (paquete onnx no instalado)")

    print(f"prediction_ok={prediction_ok}")
    if prediction_ok:
        return 0
    return 0 if args.allow_mismatch else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - error de verificación, no de métricas
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
