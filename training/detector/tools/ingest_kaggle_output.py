#!/usr/bin/env python3
"""Flatten the output downloaded by `kaggle kernels output` into artifacts/."""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts", type=Path, default=Path("training/detector/artifacts"))
    parser.add_argument("--run-log", type=Path, default=Path("training/detector/kaggle_run.log"))
    args = parser.parse_args()
    root = args.artifacts

    nested = root / "artifacts"
    if nested.is_dir():
        for item in list(nested.iterdir()):
            target = root / item.name
            if target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            shutil.move(str(item), str(target))
        nested.rmdir()
        print(f"flattened {nested}")

    for name in ("yolo26n.pt", "yolo11n.pt", "pipeline.py", "__pycache__"):
        path = root / name
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
            print(f"removed {path}")

    for log in root.glob("*.log"):
        args.run_log.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(log), str(args.run_log))
        print(f"moved {log} -> {args.run_log}")

    for required in ("billetes_detector.onnx", "best.pt", "metrics.json", "subset_recall.json"):
        path = root / required
        print(f"{'OK ' if path.exists() else 'MISSING '} {path}")


if __name__ == "__main__":
    main()
