#!/usr/bin/env python3
"""Build the Kaggle notebook from pipeline.py.

The pipeline source is embedded verbatim in a ``%%writefile`` cell so the
notebook is self-contained and the local copy stays the single source of
truth.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
KERNEL = HERE.parent / "kernel"
PIPELINE = KERNEL / "pipeline.py"
NOTEBOOK = KERNEL / "acompana-detector.ipynb"
_COUNTER = 0


def _next_id() -> str:
    global _COUNTER
    _COUNTER += 1
    return f"cell-{_COUNTER:02d}"


def code(source: str) -> dict:
    return {
        "cell_type": "code",
        "id": _next_id(),
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": source.splitlines(keepends=True),
    }


def markdown(source: str) -> dict:
    return {
        "cell_type": "markdown",
        "id": _next_id(),
        "metadata": {},
        "source": source.splitlines(keepends=True),
    }


INTRO = """# Acompaña — detector de cajas de una sola clase

Primera etapa del pipeline de dos etapas: localizar billetes (cualquier
denominación y orientación) y entregar cajas al clasificador.

**Decisiones de este notebook**

- Todas las etiquetas se colapsan a la clase `0 = billete`: el detector no aprende denominación.
- Al split de entrenamiento se le añade **una copia rotada por imagen**, con el ángulo asignado de forma balanceada entre 90°, 180° y 270°. Las cajas normalizadas se remapean y se verifican contra los píxeles rotados antes de entrenar.
- `yolo26n.pt` (Ultralytics 8.4.220). Si el checkpoint no carga, el pipeline cae a `yolo11n.pt` y lo registra en `train_meta.json`.
- 640 px, batch 32, 50 épocas, paciencia 15, T4. Límite de tiempo de 2,8 h dentro de Ultralytics y un tope duro de 3 h en el runner.
- Evaluación estándar en val/test más recall por instancia en subconjuntos vertical, pequeño y en test rotado 90°/270°.
- Exportación ONNX opset 17 con entrada fija `[1,3,640,640]`.
- El informe compara la localización contra el detector actual de 7 clases en el mismo test. La referencia CopReader (Universidad del Valle) reporta que Roboflow no rotaba las cajas; aquí imagen y cajas se rotan juntas y se verifica.

**Presupuesto:** ~3 h de GPU. **Dataset:** `juandavid03/billetes-det-v2-payload`
(14.963 imágenes, 15.452 instancias, splits heredados de v1).
"""


SETUP = '''import os
import subprocess
import sys
import time
from pathlib import Path

WORK = Path("/kaggle/working")
print("python:", sys.version)
print(subprocess.run(["nvidia-smi"], capture_output=True, text=True).stdout)

subprocess.run(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "-q",
        "ultralytics==8.4.220",
        "onnx",
        "onnxslim",
        "onnxruntime",
    ],
    check=True,
)

import numpy as np
import onnx
import onnxruntime as ort
import torch
import ultralytics

print("ultralytics:", ultralytics.__version__)
print("torch:", torch.__version__, "cuda:", torch.version.cuda)
print("cuda available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("gpu:", torch.cuda.get_device_name(0))
print("onnx:", onnx.__version__, "onnxruntime:", ort.__version__)
print("numpy:", np.__version__)

os.environ["PYTHONHASHSEED"] = "42"
'''


RUNNER = '''import json
import subprocess
import sys
import time
from pathlib import Path

WORK = Path("/kaggle/working")


def run(stage, timeout=None, allow_timeout=False, extra=()):
    command = [
        sys.executable,
        str(WORK / "pipeline.py"),
        "--work",
        str(WORK),
        stage,
        *extra,
    ]
    print("+", " ".join(command), flush=True)
    started = time.time()
    exit_code = 0
    try:
        completed = subprocess.run(command, timeout=timeout)
        exit_code = completed.returncode
    except subprocess.TimeoutExpired:
        exit_code = 124
        print(f"!! stage {stage} exceeded {timeout}s and was killed", flush=True)
    elapsed = time.time() - started
    print(f"[stage {stage}] exit={exit_code} elapsed={elapsed / 60:.1f} min", flush=True)
    if exit_code != 0 and not (allow_timeout and exit_code == 124):
        raise SystemExit(f"stage {stage} failed with exit code {exit_code}")
    return exit_code


print("ready")
'''


def main() -> None:
    pipeline_source = PIPELINE.read_text(encoding="utf-8")
    if not pipeline_source.startswith("#!"):
        raise SystemExit("pipeline.py must start with a shebang")
    cells = [
        markdown(INTRO),
        markdown("## 0. Entorno\n\nInstala la versión fijada de Ultralytics y comprueba la GPU."),
        code(SETUP),
        markdown(
            "## 1. Pipeline reproducible\n\n"
            "La celda siguiente escribe `pipeline.py` en `/kaggle/working`. "
            "El mismo archivo está en `training/detector/kernel/pipeline.py`."
        ),
        code("%%writefile /kaggle/working/pipeline.py\n" + pipeline_source),
        markdown("### Runner de etapas\n\nCada etapa es un subproceso y deja su código de salida en el log."),
        code(RUNNER),
        markdown(
            "## 2. Preparar el dataset\n\n"
            "Extrae el payload, colapsa etiquetas a la clase 0, añade rotaciones "
            "exactas de 90°, 180° y 270° al train y valida las cajas rotadas "
            "contra los píxeles. Falla si la verificación no pasa."
        ),
        code('run("prep", timeout=2400)'),
        markdown(
            "## 3. Entrenar\n\n"
            "YOLO26n, 640 px, batch 32, 50 épocas, paciencia 15, T4. "
            "El tope de 3 h deja un `best.pt` válido aunque se alcance el límite."
        ),
        code(
            'exit_code = run("train", timeout=10800, allow_timeout=True)\n'
            'best = WORK / "runs" / "detector_1cls" / "weights" / "best.pt"\n'
            'assert best.exists(), "training finished without best.pt"\n'
            'print("best.pt:", best, best.stat().st_size, "bytes")\n'
            'if exit_code == 124:\n'
            '    print("WARNING: hard timeout reached; metrics come from the last saved checkpoint")'
        ),
        markdown(
            "## 4. Evaluar\n\n"
            "mAP50, mAP50-95, precisión y recall en val/test; recall por instancia "
            "en vertical, pequeño y test rotado 90°/270°."
        ),
        code(
            'try:\n'
            '    run("eval", timeout=5400)\n'
            'except SystemExit as exc:\n'
            '    print("EVAL FAILED:", exc)\n'
            '    print("package will still copy the checkpoint and any available metrics")'
        ),
        markdown("## 5. Exportar ONNX\n\nOpset 17, entrada fija `[1,3,640,640]`; se verifica la forma real de salida y la paridad con PyTorch."),
        code(
            'try:\n'
            '    run("export", timeout=1800)\n'
            'except SystemExit as exc:\n'
            '    print("EXPORT FAILED:", exc)\n'
            '    print("the exact error is in the log above; package will still copy best.pt")'
        ),
        markdown("## 6. Empaquetar\n\nCopia los entregables a `/kaggle/working/artifacts` y elimina el dataset temporal para que la descarga sea pequeña."),
        code('run("package", timeout=600)'),
        markdown("## 7. Resumen"),
        code(
            'import json\n'
            'from pathlib import Path\n'
            'art = WORK / "artifacts"\n'
            'manifest = json.loads((art / "MANIFEST.json").read_text())\n'
            'print(json.dumps(manifest["deliverables"], indent=2))\n'
            'for item in manifest["files"]:\n'
            '    print(f"{item[\'name\']:45s} {item[\'bytes\'] / 1e6:8.2f} MB  {item[\'sha256\'][:16]}")\n'
            'metrics_path = art / "metrics.json"\n'
            'if metrics_path.exists():\n'
            '    metrics = json.loads(metrics_path.read_text())\n'
            '    for split in ("val", "test"):\n'
            '        values = metrics[split]\n'
            '        print(split, {k: round(values[k], 4) for k in ("map50", "map50_95", "precision_best_f1", "recall_best_f1")})\n'
            '    for name, values in metrics["rotated"].items():\n'
            '        print(name, {k: round(values[k], 4) for k in ("map50", "map50_95", "precision_best_f1", "recall_best_f1")})\n'
            'else:\n'
            '    print("metrics.json is missing; inspect the eval log")'
        ),
    ]
    notebook = {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.11",
                "mimetype": "text/x-python",
                "codemirror_mode": {"name": "ipython", "version": 3},
                "pygments_lexer": "ipython3",
                "nbconvert_exporter": "python",
                "file_extension": ".py",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    NOTEBOOK.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {NOTEBOOK} ({NOTEBOOK.stat().st_size / 1e3:.1f} kB, {len(cells)} cells)")


if __name__ == "__main__":
    main()
