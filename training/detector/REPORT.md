# Detector de cajas de una sola clase — Acompaña

> **Nota de archivo:** el detector de siete clases fue retirado de la aplicación.
> Las rutas `models/vision/billetes_yolo26n.onnx` de este informe son históricas
> y ya no existen en el proyecto; se conservan como evidencia de la comparación.

**Estado:** completado. Entrenamiento de 50 épocas en 2,822 h; `best.pt` (época 46)
y ONNX verificados. La evaluación estándar de val/test/rotados terminó en Kaggle;
el recall por subconjunto se reprodujo localmente en CPU y está en la sección 6.4.

**Para retomar si la sesión se interrumpe:**

```bash
kaggle kernels status juandavid03/acompana-detector-cajas
kaggle kernels output juandavid03/acompana-detector-cajas -p training/detector/artifacts
python training/detector/tools/ingest_kaggle_output.py
python training/detector/verify_onnx.py \
  --model training/detector/artifacts/billetes_detector.onnx \
  --out-dir training/detector/artifacts
python training/detector/tools/compare_models.py \
  --old-onnx models/vision/billetes_yolo26n.onnx \
  --new-onnx training/detector/artifacts/billetes_detector.onnx \
  --data-root "/home/juan-david/Documentos/Semestre_VIII/TAM/proyecto final/data/processed/billetes_det_v2" \
  --split test --out training/detector/artifacts/comparison.json
```

El notebook de Kaggle ya terminó (`COMPLETE`). Si se necesita reejecutar, el
estado se consulta con `kaggle kernels status`; la descarga solo funciona cuando
el estado es `COMPLETE` o `ERROR`.

## 1. Objetivo

Primera etapa de un pipeline de dos etapas: localizar billetes colombianos
(cualquier denominación y orientación) y entregar cajas al clasificador. Este
detector **no aprende denominación**: todas las etiquetas se colapsan a
`0 = billete`.

La hipótesis de trabajo es que el detector actual de 7 clases confunde
5.000 con 20.000 por sesgo de clase a distancia y falla en billetes verticales.
Separar localización y clasificación debe mejorar ambas cosas.

## 2. Datos

| Campo | Valor |
|---|---|
| Dataset | `billetes_det_v2` |
| Kaggle | `juandavid03/billetes-det-v2-payload` (1.08 GB, `billetes_det_v2.zip.bin`) |
| Imágenes originales | 14.963 |
| Instancias originales | 15.452 |
| Splits originales | train 10.322 / val 2.265 / test 2.376 |
| Clases originales | 0=100000, 1=5000, 2=50000, 3=10000, 4=2000, 5=20000, 6=1000 |
| Formato | YOLO detección, cajas normalizadas |

Etiquetas colapsadas a una clase y aumentación offline:

| Split | Imágenes | Instancias originales | Rotadas |
|---|---:|---:|---:|
| train | 10.322 + 10.322 rotadas = 20.644 | 10.713 | 3.441 a 90°, 3.441 a 180°, 3.440 a 270° |
| val | 2.265 | 2.316 | 0 |
| test | 2.376 | 2.423 | 0 |
| **Total en disco** | **25.285** | **15.452** | **10.322** |

Las 10.322 copias rotadas son las mismas instancias de train remapeadas; no se
suman aparte en la columna de instancias.

La verificación local del prep completo dio un dataset de 2,375 GiB, con
`max_crop_abs_diff = 0.000` entre el recorte original rotado y el recorte de la
caja transformada. El montaje visual está en `artifacts/rotation_check.jpg` y
`rotation_self_test.json` conserva el detalle.

La rotación remapea las cajas normalizadas así (convención `cv2.rotate`):

- 90° horario: `(cx, cy, w, h) -> (1-cy, cx, h, w)`
- 180°: `(cx, cy, w, h) -> (1-cx, 1-cy, w, h)`
- 270°: `(cx, cy, w, h) -> (cy, 1-cx, h, w)`

Se verificó con un rectángulo sintético (desviación máxima ≤ 1 px) y con 75
pares de recortes reales (diferencia media absoluta 0.000).

**Decisión de presupuesto:** se añade **una copia rotada por imagen**, no las
tres, con el ángulo asignado de forma balanceada (3.441 a 90°, 3.441 a 180°,
3.440 a 270°). Así el conjunto de train contiene las tres rotaciones y duplica
las imágenes (20.644) sin triplicar el tiempo de GPU. Generar las tres copias
por imagen daría 41.288 imágenes y, a la velocidad medida en la T4, superaría
las 3 h. El dataset original ya contiene 5.028 instancias verticales en train;
las rotaciones añaden las orientaciones giradas y los billetes boca abajo.

## 3. Método

- Modelo base: `yolo26n.pt` (Ultralytics 8.4.220). Si no carga, el pipeline cae
  a `yolo11n.pt` y lo registra en `train_meta.json`.
- 640 px, batch 32, 50 épocas, paciencia 15, `close_mosaic=10`, `cos_lr=True`,
  semilla 42, T4.
- Tope de pared de 2,8 h con callback; tope duro de 3 h en el runner del
  notebook. Un `best.pt` válido queda guardado en cada época.
- Aumentación de Ultralytics por defecto (mosaic, escala, traslación, flip
  horizontal, HSV) más las rotaciones exactas offline.
- Evaluación: mAP50, mAP50-95, precisión y recall de Ultralytics en val/test;
  recall por instancia con IoU 0.5 en los subconjuntos vertical (`h > w`),
  pequeño (`área < 10 %`), horizontal y en test rotado 90°/270°.
- Exportación ONNX opset 17, entrada fija `[1,3,640,640]`.

### 3.1 Protocolo de evaluación

- mAP, precisión y recall estándar: `model.val(..., conf=0.001, iou=0.7, plots=True)`
  de Ultralytics. Su `Recall` se reporta en el mejor umbral F1, no a una
  confianza fija; por eso se añade la tabla de confianza fija.
- Recall por instancia: predicciones a `conf=0.001`, `max_det=300`; emparejamiento
  greedy por IoU descendente con umbral 0.5, independiente de la confianza; luego
  se filtran las parejas por confianza 0.25, 0.50 y 0.90. Es el mismo
  emparejamiento para el modelo nuevo y para el de 7 clases, así que la
  comparación es directa.
- Subconjuntos por instancia: `vertical` si `h > w`; `small` si `w*h < 0.10`;
  `vertical_small` si cumple ambos. También se reporta recall por imagen
  (todas las cajas de la imagen detectadas) para el subconjunto.
- Intervalos de confianza del 95 % de Wilson para el recall a conf 0.25.
- Test rotado: se rotan imagen y cajas juntas 90° y 270° y se repite el protocolo.
  Es una prueba de generalización de orientación, no una captura real.

## 4. Comandos y códigos de salida

### 4.1 Local

```bash
# Preparación completa local (validación del pipeline, no del entrenamiento)
python training/detector/kernel/pipeline.py --work training/detector/.local_prep prep \
  --raw "/home/juan-david/Documentos/Semestre_VIII/TAM/proyecto final/data/processed/billetes_det_v2" \
  --self-test-samples 24
# exit 0; 25.285 imágenes; 2,375 GiB; rotación max_crop_abs_diff 0.000

# Smoke test CPU del stage train (dataset de 60 imágenes ya preparado)
python training/detector/kernel/pipeline.py --work /tmp/opencode/det_smoke train \
  --device cpu --epochs 2 --imgsz 320 --batch 8 --workers 0 --model yolo26n.pt \
  --max-hours 0.1 --patience 5 --close-mosaic 1
# exit 0; 2 épocas completadas en 0.4 min; best.pt generado

# Recall por subconjunto con el ONNX exportado (CPU, sin GPU)
# Requiere .local_prep/det_dataset y .local_prep/eval_rot; ambos los crea
# `pipeline.py eval` (el stage eval de Kaggle los generó antes del OOM).
python training/detector/tools/eval_subsets_onnx.py \
  --onnx training/detector/artifacts/billetes_detector.onnx \
  --dataset training/detector/.local_prep/det_dataset \
  --rot-root training/detector/.local_prep/eval_rot \
  --out training/detector/artifacts/subset_recall.json \
  --markdown training/detector/artifacts/eval_tables.md
# exit 0; 4 sets, 9.393 imágenes, ~4,5 min

# Comparación 7 clases vs 1 clase en el mismo test
python training/detector/tools/compare_models.py \
  --old-onnx models/vision/billetes_yolo26n.onnx \
  --new-onnx training/detector/artifacts/billetes_detector.onnx \
  --data-root "/home/juan-david/Documentos/Semestre_VIII/TAM/proyecto final/data/processed/billetes_det_v2" \
  --split test --out training/detector/artifacts/comparison.json
# exit 0; old y new evaluados sobre 2.376 imágenes / 2.423 instancias

# Verificación del ONNX y muestras
python training/detector/verify_onnx.py \
  --model training/detector/artifacts/billetes_detector.onnx \
  --out-dir training/detector/artifacts --thresholds 0.25 0.9
# exit 0; input [1,3,640,640], output [1,300,6], opset 17
```

### 4.2 Kaggle

```bash
kaggle datasets files juandavid03/billetes-det-v2-payload
# exit 0; billetes_det_v2.zip.bin, 1.110.479.894 bytes

kaggle kernels push -p training/detector/kernel
# exit 0; "Kernel version 1 successfully pushed"
# aviso: el tag "banknotes" no era válido; se eliminó del metadata local

kaggle kernels status juandavid03/acompana-detector-cajas
# ... KernelWorkerStatus.RUNNING ...
# 2026-12-08T18:00:28-05:00 KernelWorkerStatus.COMPLETE

kaggle kernels output juandavid03/acompana-detector-cajas \
  -p training/detector/artifacts
# exit 0; 40 archivos, 26 MB descargados (incluye el log del kernel)
python training/detector/tools/ingest_kaggle_output.py
# exit 0; aplana artifacts/artifacts, mueve el log a training/detector/kaggle_run.log
```

Etapas dentro del notebook (del log del kernel):

| Etapa | Exit | Tiempo |
|---|---:|---:|
| prep | 0 (implícito; el train usó 20.644 imágenes) | ~3 min |
| train | 0 | 170,5 min |
| eval | **1** (OOM de CUDA en el `predict` de subconjuntos) | 3,3 min |
| export | 0 | 0,1 min |
| package | 0 | 0,0 min |

## 5. Entorno de entrenamiento

- GPU observada en los logs: `GPU T4 x2` (el pipeline usa `device=0`).
- Python 3.13.16, CUDA 13.0, NVIDIA-SMI 580.178.04.
- Ultralytics 8.4.220 (fijado en el notebook).
- Config efectiva confirmada en el log: `epochs=50`, `batch=32`, `imgsz=640`,
  `patience=15`, `close_mosaic=10`, `seed=42`, `deterministic=True`,
  `optimizer=auto`, `cos_lr=True`, `cache=False`, `workers=4`, `time=None`
  (el tope se aplica con callback), `model=yolo26n.pt`.
- Entrenamiento completado: **50 épocas en 2,822 h de bucle**; el stage de
  train midió 170,3 min (2,839 h de pared), sin que hiciera falta el callback
  de 2,8 h (`stop_reason: null`).
- `best.pt` corresponde a la **época 46** (mejor `mAP50-95` en `results.csv`:
  0,9507); la época 50 cerró en 0,94906. El checkpoint tiene 5.454.725 bytes y
  SHA-256 `b9fd0d785c34cc21cf3ad69dffd15e2cbeb72e6057414103a21b8442607a6a3e`.
- El CSV de resultados de esta versión de Ultralytics no incluye columna
  `fitness`; el `train_meta.json` del artefacto corrige la mejor época usando
  `metrics/mAP50-95(B)`.

## 6. Resultados

### 6.1 Modelo nuevo

Métricas estándar de Ultralytics sobre `best.pt` (época 46), tomadas del log del
kernel. La etapa de evaluación estándar terminó correctamente; el fallo posterior
de recall por subconjunto se explica en 6.4.

| Split | mAP50-95 | mAP50 | Precision (best F1) | Recall (best F1) |
|---|---:|---:|---:|---:|
| val | 0.9489 | 0.9899 | 0.9926 | 0.9908 |
| test | 0.9552 | 0.9900 | 0.9992 | 0.9932 |
| test rot90 | 0.953 | 0.9900 | 0.997 | 0.9955 |
| test rot270 | 0.952 | 0.9901 | 0.998 | 0.9946 |

El test rotado 90°/270° mantiene mAP50 ≈ 0.990, lo que indica que la
augmentación offline sí enseña invariancia de orientación. Estas cifras son de
1 clase; no son directamente comparables con el mAP promedio de 7 clases del
modelo antiguo. La figura `artifacts/val_batch0_pred.jpg` muestra cajas
ajustadas en billetes horizontales y verticales con confianza ~0.9-1.0.

La reproducción local en CPU con el mismo `best.pt` dio val
0.9480/0.9899/0.9931/0.9909 y test 0.9552/0.9900/0.9989/0.9930; las diferencias
con el log de GPU son menores que 0.001.

### 6.2 Línea base: detector actual de 7 clases

Se reevaluó el ONNX desplegado (`models/vision/billetes_yolo26n.onnx`) con
Ultralytics 8.4.220 sobre el split test original de 7 clases (2.376 imágenes,
2.423 instancias), en CPU:

| mAP50-95 | mAP50 | Precision | Recall |
|---:|---:|---:|---:|
| 0.9290 | 0.9948 | 0.9811 | 0.9803 |

Comando exacto: `YOLO("models/vision/billetes_yolo26n.onnx").val(data=.../data.yaml, split="test", imgsz=640, batch=32, device="cpu", conf=0.001, iou=0.7)`.

Matching propio a IoU 0.5 y confianza fija (no es el mismo criterio que el
`Recall` de Ultralytics, que se reporta en el mejor umbral F1):

| conf | TP | FP | FN | Precision | Recall |
|---:|---:|---:|---:|---:|---:|
| 0.25 | 1.864 | 596 | 559 | 0.7577 | 0.7693 |
| 0.50 | 1.842 | 557 | 581 | 0.7678 | 0.7602 |
| 0.90 | 1.734 | 436 | 689 | 0.7991 | 0.7156 |

Subconjuntos con el mismo matching:

| Subconjunto | n GT | R@0.25 | R@0.50 | R@0.90 |
|---|---:|---:|---:|---:|
| vertical (`h>w`) | 1.112 | 0.8067 | 0.7959 | 0.7527 |
| horizontal | 1.311 | 0.7376 | 0.7300 | 0.6842 |
| pequeño (`área<10 %`) | 90 | 0.6889 | 0.6333 | 0.4778 |
| vertical y pequeño | 64 | 0.6719 | 0.6094 | 0.4375 |

Denominación del modelo de 7 clases entre las cajas localizadas a conf ≥ 0.25:
1.859/1.864 correctas (0.9973). La matriz de confusión 7×7 está en
`artifacts/old_7class_test.json`. En este split, la confusión 5.000↔20.000 que
motivó el rediseño **no se reprodujo**: 3 casos 5.000→20.000 y 0 casos
20.000→5.000 de 2.423 instancias. El subconjunto pequeño tiene solo 90
instancias, así que no alcanza para validar la falla observada en cámara.

### 6.3 Comparación directa contra el detector de 7 clases

Ambos ONNX se evaluaron con el mismo código (`tools/compare_models.py`), las
mismas 2.376 imágenes y 2.423 etiquetas del test, IoU 0.5 y emparejamiento
class-agnostic. Esta tabla sí es manzana con manzana; el mAP de 7 clases de 6.2
no lo es.

| Modelo | conf | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| 7 clases | 0.25 | 1.864 | 596 | 559 | 0.7577 | 0.7693 |
| 7 clases | 0.50 | 1.842 | 557 | 581 | 0.7678 | 0.7602 |
| 7 clases | 0.90 | 1.734 | 436 | 689 | 0.7991 | 0.7156 |
| 1 clase | 0.25 | 2.382 | 65 | 41 | 0.9734 | 0.9831 |
| 1 clase | 0.50 | 2.376 | 42 | 47 | 0.9826 | 0.9806 |
| 1 clase | 0.90 | 2.271 | 10 | 152 | 0.9956 | 0.9373 |

| Subconjunto | 7 clases R@0.25 | 1 clase R@0.25 | 7 clases R@0.90 | 1 clase R@0.90 |
|---|---:|---:|---:|---:|
| vertical | 0.8067 | 0.9829 | 0.7527 | 0.9272 |
| horizontal | 0.7376 | 0.9832 | 0.6842 | 0.9458 |
| pequeño | 0.6889 | 0.8556 | 0.4778 | 0.6556 |
| vertical y pequeño | 0.6719 | 0.8594 | 0.4375 | 0.6250 |

El detector de una clase sube el recall a conf 0.90 de 0.716 a 0.937 en test,
de 0.753 a 0.927 en vertical y de 0.478 a 0.656 en pequeño. La mejora grande
está en vertical y en la confianza de las cajas; el punto débil sigue siendo el
billete pequeño a 0.90 (0.656), donde el umbral de la app rechazaría ~1 de cada 3.

La comparación de denominación del modelo de 7 clases está en 6.2; el modelo
nuevo no clasifica y no tiene fila en esa matriz.

### 6.4 Recall por subconjunto y fallo de GPU en la primera evaluación

La etapa `eval` del kernel completó las cuatro validaciones estándar (val, test,
test rot90, test rot270) y luego falló al iniciar el `model.predict` del recall
por subconjunto, con este error exacto:

```text
torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 13.83 GiB.
GPU 0 has a total capacity of 14.56 GiB of which 3.96 GiB is free.
Including non-PyTorch memory, this process has 10.60 GiB memory in use.
Of the allocated memory 10.43 GiB is allocated by PyTorch...
```

Ocurrió en `predict_set` (`ultralytics/engine/predictor.py`, warmup del modelo)
después de cuatro `model.val` en el mismo proceso; el allocator de CUDA retenía
~10,4 GiB. No fue un fallo del entrenamiento ni de las métricas estándar. El
pipeline local se corrigió para usar `--predict-batch 8`, `gc.collect()` y
`torch.cuda.empty_cache()` antes del `predict`. El recall se recalculó en CPU
con el ONNX exportado y el mismo `best.pt`, sin GPU.

| Set | Subconjunto | n GT | R@0.25 | R@0.50 | R@0.90 | IC 95 % (R@0.25) |
|---|---|---:|---:|---:|---:|---|
| val | all | 2.316 | 0.9741 | 0.9724 | 0.9123 | [0.9668, 0.9798] |
| val | vertical | 993 | 0.9728 | 0.9698 | 0.8973 | [0.9607, 0.9812] |
| val | small | 82 | 0.8415 | 0.8415 | 0.5976 | [0.7474, 0.9049] |
| val | vertical_small | 31 | 0.8387 | 0.8387 | 0.5484 | [0.6737, 0.9291] |
| test | all | 2.423 | 0.9831 | 0.9806 | 0.9373 | [0.9771, 0.9875] |
| test | vertical | 1.112 | 0.9829 | 0.9820 | 0.9272 | [0.9735, 0.9890] |
| test | small | 90 | 0.8556 | 0.8556 | 0.6556 | [0.7684, 0.9136] |
| test | vertical_small | 64 | 0.8594 | 0.8594 | 0.6250 | [0.7538, 0.9242] |
| test rot90 | all | 2.423 | 0.9773 | 0.9728 | 0.9315 | [0.9706, 0.9825] |
| test rot90 | small | 90 | 0.8333 | 0.7889 | 0.6111 | [0.7431, 0.8963] |
| test rot270 | all | 2.423 | 0.9839 | 0.9765 | 0.9327 | [0.9781, 0.9882] |
| test rot270 | small | 90 | 0.8889 | 0.8444 | 0.6222 | [0.8074, 0.9385] |

La tabla completa (horizontal, medium, large, horizontal_small y el
TP/FP/FN por confianza) está en `artifacts/eval_tables.md`. A conf 0.25, el
detector detecta **todas** las cajas de la imagen en 2.210/2.265 imágenes de val
y 2.340/2.376 de test. En el subconjunto vertical de test, 1.060/1.075 imágenes
quedan completas; en pequeño, 64/74.

El patrón es claro: a 0.25 el recall es 0.97-0.98 y en pequeño baja a 0.84-0.86;
a 0.90 el recall global cae a 0.91-0.94 y el pequeño a 0.60-0.66. El umbral
0.90 de la app actual es demasiado estricto para la etapa 1 sola, sobre todo en
billetes pequeños/lejanos. La etapa 2 debe aportar la confianza de clase y
calibrar el umbral conjunto.

## 7. ONNX

Ruta final: `training/detector/artifacts/billetes_detector.onnx`.

| Propiedad | Valor |
|---|---|
| Opset | **17** |
| Entrada | `images`, `[1, 3, 640, 640]`, float32 |
| Salida | `output0`, **`[1, 300, 6]`** (end-to-end, sin NMS externo) |
| Semántica de fila | `x1, y1, x2, y2, score, class_id` en píxeles de la entrada 640 |
| Clases | `{0: 'billete'}` |
| Metadata | `end2end=True`, `task=detect`, `imgsz=[640,640]` |
| Tamaño | 9.863.571 bytes |
| SHA-256 | `e83eacbe8839665448f1f888c54437545ab7706c3ccee1f729c00d34197e037f` |

La exportación se hizo con `nms=False` (la cabeza end-to-end de YOLO26 ya
produce 300 cajas) y `simplify=True`. El contrato coincide con el que espera
`app/vision.py` en forma (`[1,300,6]`), pero **no** en el mapa de clases: la app
verifica que `names` sea el mapa de 7 denominaciones y aquí es `{0: billete}`.
No debe sustituirse el ONNX de la app sin la etapa 2.

### 7.1 Verificación local

Comando: `python training/detector/verify_onnx.py --model training/detector/artifacts/billetes_detector.onnx --out-dir training/detector/artifacts --thresholds 0.25 0.9`
(exit 0). Resultado en `artifacts/onnx_local_check.json`.

| Muestra | Detecciones ≥0.25 | ≥0.90 | Confianzas |
|---|---:|---:|---|
| `assets/samples/20000.jpg` | 2 | 0 | 0.5377, 0.2547 (cajas casi de frame completo) |
| `assets/samples/dos-billetes.jpg` | 2 | 2 | 0.9134 y 0.9022 (cajas ajustadas a cada billete) |

Hallazgo honesto: en `20000.jpg` el billete llena el encuadre y el detector
devuelve una caja de frame completo con confianza 0.54; con el umbral 0.90 de la
app actual no habría detección. En `dos-billetes.jpg` ambas cajas superan 0.90.
La confianza de esta etapa no está calibrada para el umbral 0.90: la etapa 2
debe combinarla con `P(clase | recorte)` o calibrar el umbral de propuestas.
Las imágenes anotadas están en `artifacts/predictions/`.

El `best.pt` en PyTorch da 0.97 en `20000.jpg`, mientras que el ONNX end2end da
0.54. La diferencia es del camino de inferencia (cabeza end2end exportada vs
predictor PyTorch), no de un archivo corrupto: en `dos-billetes.jpg` ambos dan
~0.90, la paridad de `onnx_check.json` en una imagen de validación fue 0.971 vs
0.961 y el ONNX mantiene recall 0.937 a conf 0.90 en test. Aun así, la
calibración de confianza del ONNX debe validarse en la app antes de fijar el
umbral final.

## 8. Limitaciones

- Los splits son los heredados de v1; no hay garantía de separación por sesión
  de captura. Las métricas pueden estar infladas por frames parecidos entre
  train y test.
- El detector de una clase no clasifica denominación; la confusión 5.000/20.000
  se traslada al clasificador de la etapa 2 y debe medirse allí.
- Las cajas del dataset son axis-aligned y algunas incluyen fondo; el detector
  aprende esa convención, no una segmentación perfecta del billete.
- El subconjunto pequeño de test (90 instancias) tiene intervalos de confianza
  amplios; no permite conclusiones finas por distancia.
- No se probó en video ni en la cámara del usuario; solo en el split de test y
  en dos muestras locales.
- El ONNX nuevo no es compatible con `app/vision.py` sin adaptar el mapa de
  clases (el contrato de forma coincide, pero `names` es `{0: billete}` y falta
  el clasificador).
- La confianza de la etapa 1 no está calibrada para el umbral 0.90 de la app:
  en `20000.jpg` la mejor caja quedó en 0.54 aunque el billete llena el frame.
  La etapa 2 debe combinar `P(detección) × P(clase | recorte)` o calibrar el
  umbral de propuestas; no se debe bajar el umbral sin medir falsos positivos.
- La primera corrida de evaluación en Kaggle falló en el `predict` de
  subconjuntos por OOM de CUDA después de cuatro validaciones. El recall se
  reprodujo en CPU con el mismo `best.pt` y el mismo dataset; el notebook local
  ya incluye el fix (`predict_batch=8`, `empty_cache`), pero esa corrida no se
  volvió a ejecutar en GPU.
- El detector actual de 7 clases no mostró la confusión 5.000↔20.000 en este
  split (3 casos de 5.000→20.000, 0 de 20.000→5.000). La falla observada en
  cámara probablemente depende de distancia, blur y fondo y no está bien
  representada en el test de v2.

## 9. Referencia

C. Bolaños-Fernández y E. B. Bacca-Cortes, “Mobile Application for Recognizing
Colombian Currency with Audio Feedback for Visually Impaired People”,
*Ingeniería*, vol. 29, no. 2, e21408, 2024.
https://www.redalyc.org/journal/4988/498880092006/html

CopReader usó YOLOv5nano + MobileNetV2 con 8.640 imágenes propias, aumentación
con rotación de 90° y reportó que Roboflow no rotaba las cajas al rotar la
imagen, lo que explica parte de la caída de mAP. Este pipeline rota imagen y
cajas juntas y verifica la geometría antes de entrenar.

## 10. Artefactos

| Archivo | Estado |
|---|---|
| `kernel/acompana-detector.ipynb` | ejecutado (versión 1); la copia local incluye el fix de batch de evaluación |
| `kernel/kernel-metadata.json` | listo |
| `kernel/pipeline.py` | listo, probado localmente |
| `artifacts/billetes_detector.onnx` | **listo** (9,86 MB, opset 17, `[1,300,6]`) |
| `artifacts/best.pt` | **listo** (época 46, 5,45 MB) |
| `artifacts/metrics.json` | **listo** (val/test/rotados; reproducción local CPU) |
| `artifacts/subset_recall.json` | **listo** (val/test/rotados, subconjuntos y IC) |
| `artifacts/eval_tables.md` | **listo** |
| `artifacts/onnx_check.json` | listo |
| `artifacts/onnx_local_check.json` | listo |
| `artifacts/predictions/` | listo (`20000.jpg`, `dos-billetes.jpg`) |
| `artifacts/old_7class_test.json` | listo (línea base) |
| `artifacts/old_7class_ultralytics_test.json` | listo (mAP estándar del modelo antiguo) |
| `artifacts/comparison.json` | **listo** (7 clases vs 1 clase, mismo test) |
| `artifacts/results.csv`, curvas y matrices | listo |
| `training/detector/kaggle_run.log` | listo |

## 11. Integración en la app

El ONNX se integró en `app/box_detector.py` con dos ajustes necesarios:

- **Borde de calibración del 3 %** antes de la inferencia. Sin borde, la
  confianza en `20000.jpg` (primer plano que llena el cuadro) caía a 0,5377;
  con borde sube a 0,9846. En `dos-billetes.jpg` las cajas quedan en 0,9109 y
  0,9029, así que conserva ambas por encima de 0,90.
- **Clasificador de recortes** de `training/classifier/` para la denominación.
  La confianza final es `P(caja) × P(clase)`.

Prueba end-to-end sobre 500 imágenes de test: 507/508 cajas localizadas,
exactitud de clase 1,000, 486 cajas con confianza ≥0,90 y precisión 1,000 en
ese umbral. A 0,25× de escala (100 imágenes): recall de caja 0,875, exactitud
de clase 1,000 y 62/104 anuncios ≥0,90, todos correctos. Latencia local del
pipeline completo: ~79–83 ms por frame en CPU.

Con el umbral de anuncio actual 0,90: 486/507 cajas en el test de 500 imágenes
y 62/104 a 0,25× de escala, con precisión 1,000 en ambos casos.
