# Clasificador de billetes — cómo reproducir

Esta carpeta contiene la segunda etapa del pipeline: un clasificador de 7
denominaciones que recibe el recorte de una caja del detector.

## Archivos

- `kernel/train_classifier.py`: fuente canónica del notebook (celdas con `# %%`).
- `kernel/acompana-clasificador-billetes.ipynb`: notebook publicado.
- `kernel/kernel-metadata.json`: kernel de Kaggle (GPU T4, internet, dataset payload).
- `verify_onnx.py`: verificación local con el detector real y `onnxruntime`.
- `analyze_distance.py`: análisis post-hoc por área normalizada de caja.
- `render_metrics.py`: tablas markdown desde `artifacts/metrics.json`.
- `poll_kaggle.sh`: poll del kernel y descarga filtrada de artefactos.
- `download_artifacts.py`: lista y descarga archivos selectos de la salida de Kaggle.
- `extract_remote_artifacts.py`: si Kaggle empaqueta todo en `_output_.zip`, extrae solo `artifacts/` por HTTP Range.

## Resultado del run

- Test real: accuracy 0,99587; balanced accuracy 0,99613; 10 errores/2.423.
- Test vertical (90°+270°): accuracy 0,99752; balanced accuracy 0,99769; 12 errores/4.846.
- 20.000→5.000: 0/374 real y 0/748 vertical. Residual 5.000→20.000: 5/360 real y 7/720 vertical.
- ONNX verificado localmente sobre `assets/samples/20000.jpg` en 0°, 90° y 270°.

Detalle completo en [`REPORT.md`](REPORT.md).

## Flujo

```bash
# 1. Regenerar el notebook desde la fuente
python3 training/classifier/kernel/build_notebook.py

# 2. Publicar en Kaggle
kaggle kernels push -p training/classifier/kernel

# 3. Esperar y descargar solo artifacts/
training/classifier/poll_kaggle.sh
# Si Kaggle empaqueta todo en _output_.zip (2-3 GB), el poller usa
# extract_remote_artifacts.py para leer solo artifacts/ por HTTP Range.

# 4. Verificación local del ONNX (usa el detector real sobre assets/samples/20000.jpg)
.venv/bin/python training/classifier/verify_onnx.py

# 5. Tablas y análisis complementario
python3 training/classifier/render_metrics.py
python3 training/classifier/analyze_distance.py
```

## Smoke test local (CPU, sin Kaggle)

```bash
ACOMPANA_SKIP_INSTALL=1 ACOMPANA_SMOKE=1 \
ACOMPANA_WORK=/tmp/opencode/cls_smoke \
ACOMPANA_DATA_ROOT="/home/juan-david/Documentos/Semestre_VIII/TAM/proyecto final/data/processed/billetes_det_v2" \
ACOMPANA_MAX_IMAGES=120 ACOMPANA_EPOCHS=1 ACOMPANA_IMGSZ=64 ACOMPANA_BATCH=16 \
ACOMPANA_DEVICE=cpu \
python3 training/classifier/kernel/train_classifier.py
```

El smoke test usa un subconjunto y 64 px; no produce métricas válidas. Sirve
para validar el flujo completo (recortes, entrenamiento, evaluación, ONNX).
Requiere un entorno con `ultralytics`, `torch`, `onnx` y `onnxruntime` (por
ejemplo, el venv usado para el smoke test).

## Orden de clases

`0=100000, 1=5000, 2=50000, 3=10000, 4=2000, 5=20000, 6=1000`.
El índice de salida del ONNX es exactamente ese id YOLO.
