#!/usr/bin/env python3
"""Local verification of the exported banknote-box ONNX.

Checks the input/output contract, runs both project samples and writes
annotated images with boxes only (no denomination). Supports the preferred
end-to-end output ``[1, 300, 6]`` and the raw ``[1, 4+nc, N]`` layout.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

DEFAULT_SAMPLES = (
    "assets/samples/20000.jpg",
    "assets/samples/dos-billetes.jpg",
)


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


def decode_end2end(output: np.ndarray, scale: float, pad_x: int, pad_y: int, width: int, height: int):
    detections = []
    for row in output[0]:
        confidence = float(row[4])
        if confidence < 0.001 or not np.isfinite(row[:6]).all():
            continue
        class_id = int(round(float(row[5])))
        x1 = float(np.clip((row[0] - pad_x) / scale, 0, width))
        y1 = float(np.clip((row[1] - pad_y) / scale, 0, height))
        x2 = float(np.clip((row[2] - pad_x) / scale, 0, width))
        y2 = float(np.clip((row[3] - pad_y) / scale, 0, height))
        if x2 > x1 and y2 > y1:
            detections.append((x1, y1, x2, y2, confidence, class_id))
    return detections


def decode_raw(output: np.ndarray, scale: float, pad_x: int, pad_y: int, width: int, height: int):
    """Fallback: [1, 4+nc, N] with xywh and class scores."""
    data = output[0].T
    boxes_xywh = data[:, :4]
    scores = data[:, 4:]
    class_ids = scores.argmax(axis=1)
    confidences = scores.max(axis=1)
    keep = confidences >= 0.001
    boxes_xywh, confidences, class_ids = boxes_xywh[keep], confidences[keep], class_ids[keep]
    if not len(boxes_xywh):
        return []
    cx, cy, bw, bh = boxes_xywh.T
    x1 = (cx - bw / 2 - pad_x) / scale
    y1 = (cy - bh / 2 - pad_y) / scale
    w = bw / scale
    h = bh / scale
    indices = cv2.dnn.NMSBoxes(
        [[float(x1[i]), float(y1[i]), float(w[i]), float(h[i])] for i in range(len(x1))],
        confidences.astype(float).tolist(),
        0.001,
        0.7,
    )
    indices = np.array(indices).reshape(-1) if len(indices) else np.zeros(0, dtype=int)
    return [
        (
            float(x1[i]),
            float(y1[i]),
            float(x1[i] + w[i]),
            float(y1[i] + h[i]),
            float(confidences[i]),
            int(class_ids[i]),
        )
        for i in indices
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--samples", nargs="*", default=list(DEFAULT_SAMPLES))
    parser.add_argument("--out-dir", type=Path, default=Path("training/detector/artifacts"))
    parser.add_argument("--thresholds", nargs="*", type=float, default=[0.25, 0.90])
    args = parser.parse_args()

    session = ort.InferenceSession(str(args.model), providers=["CPUExecutionProvider"])
    inputs = session.get_inputs()
    outputs = session.get_outputs()
    input_shape = list(inputs[0].shape)
    output_shape = list(outputs[0].shape)
    metadata = session.get_modelmeta().custom_metadata_map

    opset = None
    try:
        import onnx

        model = onnx.load(str(args.model))
        opset = [{"domain": item.domain or "ai.onnx", "version": item.version} for item in model.opset_import]
    except Exception as exc:  # pragma: no cover - optional dependency
        opset = f"unavailable: {exc!r}"

    if input_shape != [1, 3, 640, 640]:
        raise SystemExit(f"unexpected input shape {input_shape}; expected [1, 3, 640, 640]")

    rows = []
    out_dir = args.out_dir
    pred_dir = out_dir / "predictions"
    pred_dir.mkdir(parents=True, exist_ok=True)

    for sample in args.samples:
        sample_path = Path(sample)
        image = cv2.imread(str(sample_path))
        if image is None:
            raise SystemExit(f"cannot read {sample_path}")
        height, width = image.shape[:2]
        tensor, scale, pad_x, pad_y = letterbox(image, 640)
        output = session.run(None, {inputs[0].name: tensor})[0]
        if output.ndim == 3 and output.shape[0] == 1 and output.shape[2] == 6:
            layout = "end2end"
            detections = decode_end2end(output, scale, pad_x, pad_y, width, height)
        elif output.ndim == 3 and output.shape[0] == 1:
            layout = "raw"
            detections = decode_raw(output, scale, pad_x, pad_y, width, height)
        else:
            raise SystemExit(f"unsupported output shape {output.shape}")

        annotated = image.copy()
        for x1, y1, x2, y2, confidence, class_id in detections:
            if confidence < min(args.thresholds):
                continue
            cv2.rectangle(annotated, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
            cv2.putText(
                annotated,
                f"billete {confidence:.2f}",
                (int(x1), max(14, int(y1) - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )
        target = pred_dir / sample_path.name
        cv2.imwrite(str(target), annotated)
        counts = {
            f"{threshold:.2f}": sum(1 for d in detections if d[4] >= threshold)
            for threshold in args.thresholds
        }
        rows.append(
            {
                "sample": str(sample_path),
                "image_shape": [height, width],
                "layout": layout,
                "raw_output_shape": list(output.shape),
                "detections": [
                    {
                        "box_xyxy": [round(value, 3) for value in detection[:4]],
                        "confidence": round(detection[4], 6),
                        "class_id": detection[5],
                        "box_normalized": [
                            round(detection[0] / width, 5),
                            round(detection[1] / height, 5),
                            round(detection[2] / width, 5),
                            round(detection[3] / height, 5),
                        ],
                    }
                    for detection in sorted(detections, key=lambda item: -item[4])
                ],
                "counts": counts,
                "annotated": str(target),
            }
        )

    report = {
        "model": str(args.model),
        "input_shape": input_shape,
        "output_shape": output_shape,
        "opset": opset,
        "names": metadata.get("names"),
        "task": metadata.get("task"),
        "end2end": metadata.get("end2end"),
        "samples": rows,
        "contract": {
            "input_ok": input_shape == [1, 3, 640, 640],
            "output_ok": output_shape == [1, 300, 6],
            "output_shape": output_shape,
        },
    }
    report_path = out_dir / "onnx_local_check.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
