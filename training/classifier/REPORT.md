# Clasificador de denominación de billetes — REPORT

**Estado:** `COMPLETO` — kernel de Kaggle `COMPLETE`, artefactos descargados y
ONNX verificado localmente el 2026-12-08.

## 1. Rol en el pipeline

Segunda etapa de `detector de cajas (1 clase) + clasificador (7 denominaciones)`.
El clasificador recibe el **recorte de una caja** y devuelve una de las siete
denominaciones. No localiza billetes ni verifica autenticidad.

Orden de clases, idéntico al detector y al orden de salida del ONNX:

| índice / id YOLO | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| denominación COP | 100.000 | 5.000 | 50.000 | 10.000 | 2.000 | 20.000 | 1.000 |
| carpeta de entrenamiento | `0_100000` | `1_5000` | `2_50000` | `3_10000` | `4_2000` | `5_20000` | `6_1000` |

## 2. Referencia metodológica: CopReader (Universidad del Valle)

C. Bolaños-Fernández y E. B. Bacca-Cortes, “Mobile Application for Recognizing
Colombian Currency with Audio Feedback for Visually Impaired People”,
*Ingeniería*, vol. 29, no. 2, e21408, 2024.
https://www.redalyc.org/journal/4988/498880092006/html

CopReader usó un detector YOLOv5nano y un clasificador MobileNetV2 con un
dataset propio de 8.640 imágenes (11 clases, monedas y billetes, ambas caras),
aumentación con rotación de 90° y espejo horizontal, y reportó precisión 0,96 /
recall 0,97 en la prueba con video. Este trabajo adopta la separación
detector/clasificador y la rotación, pero entrena el clasificador con 15.452
instancias y las cuatro rotaciones exactas (0°/90°/180°/270°) más espejo. Las
cifras no son comparables 1:1: el conjunto de CopReader es propio, incluye
monedas, usa 11 clases y su métrica final es con video, no con recortes de test.

CopReader también documenta que Roboflow no rotaba las cajas al rotar la
imagen. Aquí las rotaciones se aplican al recorte ya generado, de modo que no
hay remapeo de cajas ni cajas desalineadas por la aumentación.

| Aspecto | CopReader (Univalle, 2024) | Este trabajo |
|---|---|---|
| Tarea | 11 clases (monedas y billetes), ambas caras | 7 denominaciones de billetes |
| Datos | 8.640 imágenes propias | 15.452 instancias de `billetes_det_v2` |
| Arquitectura | YOLOv5nano + MobileNetV2 | detector de 1 clase + `yolo26n-cls` |
| Rotación | 90° y espejo | 0°/90°/180°/270° y espejo |
| Evaluación | foto y video con 20 usuarios | recortes val/test, orientación real y 90°/270° |
| Resultado reportado | precisión 0,96 / recall 0,97 en video | ver sección 7 (no comparable 1:1) |

## 3. Datos

- Dataset local: `/home/juan-david/Documentos/Semestre_VIII/TAM/proyecto final/data/processed/billetes_det_v2`
- Dataset Kaggle: `juandavid03/billetes-det-v2-payload` (zip `billetes_det_v2.zip.bin`, 1,11 GB).
- El notebook descomprime el payload (16,8 s) y verifica los conteos contra `stats.json` antes de entrenar.

| Denominación | Train | Val | Test |
|---|---:|---:|---:|
| 100.000 | 1.647 | 361 | 409 |
| 5.000 | 1.793 | 368 | 360 |
| 50.000 | 2.086 | 444 | 540 |
| 10.000 | 1.955 | 405 | 410 |
| 2.000 | 1.534 | 398 | 306 |
| 20.000 | 1.575 | 328 | 374 |
| 1.000 | 123 | 12 | 24 |
| **Total** | **10.713** | **2.316** | **2.423** |

La fracción de instancias verticales nativas (`h > w`) es 46,9 % en train,
42,9 % en val y 45,9 % en test. El test no es un conjunto puramente horizontal:
la evaluación rotada 90°/270° mide además el caso de un billete horizontal
presentado verticalmente.

## 4. Recortes y aumentación

- Un recorte por instancia, generado **desde las etiquetas YOLO**, nunca desde predicciones.
- Padding del **15 %** de cada dimensión de la caja por lado, recortado a los límites de la imagen.
- Cada recorte se rellena a cuadrado con gris `(114,114,114)` y se guarda a **256×256** JPEG (calidad 92). El cuadrado evita que el `Resize`/`CenterCrop` de Ultralytics recorte los extremos del billete; la etapa de red lo lleva a 224×224.
- Train: **8 orientaciones exactas** por recorte, `0°/90°/180°/270° × {sin espejo, espejo horizontal}` (transposiciones PIL, sin interpolación). Total: 10.713 × 8 = **85.704 imágenes**.
- Val/test: solo orientación real como archivos; las variantes 90°/270° se generan en memoria durante la evaluación (rotación exacta), sin escribir datasets extra.
- Desbalance: `cls_pw=0.5` (pesos de clase por frecuencia inversa suavizada, `CrossEntropyLoss(weight=...)` de Ultralytics) + las 8 orientaciones. Pesos efectivos en el orden de clases: `[0.738, 0.707, 0.656, 0.678, 0.765, 0.755, 2.701]`. No se crean imágenes sintéticas: solo transformaciones exactas de recortes reales.
- La generación de recortes tardó 149,4 s, produjo 15.452 recortes y **0 errores**.

La clase 1.000 tiene 123 instancias de train (12 en val, 24 en test); es la clase
más frágil y se reporta con su soporte.

## 5. Entrenamiento

| Parámetro | Valor |
|---|---|
| Modelo inicial | `yolo26n-cls.pt` (Ultralytics assets v8.4.0, 1.540.071 parámetros, 3,3 GFLOPs) |
| Entrada | 224×224 |
| Épocas | 30/30 completadas (sin parada temprana; guardia de 2,6 h no activada) |
| Mejor época | 22 (`top1_acc=0.99784`); la época 30 dio 0.99568 |
| Batch | 128 |
| GPU | Tesla T4, 14.912 MiB (`device=0`) |
| Semilla | 42, determinista |
| Optimizador | `auto` → `MuSGD(lr=0.01, momentum=0.9)`, `cos_lr=True` |
| AMP | Activado (FP16) |
| Aumentación en línea | `RandomResizedCrop(scale=0.7-1.0)`, flip horizontal 0.5, color jitter suave, sin borrado aleatorio |
| Pesos de clase | `cls_pw=0.5`; pesos `[0.738, 0.707, 0.656, 0.678, 0.765, 0.755, 2.701]` |
| Dropout | 0.1 |
| Dataset efectivo | 85.704 train, 2.316 val, 2.423 test |
| Duración | 8.217,9 s = **137,0 min** (2 h 17 min) |
| Duración total del kernel | 14:32–16:56 = **~2 h 24 min** (< 3 h) |

El log de entrenamiento reporta `top1_acc=0.99568` en la última época (30). El
mejor checkpoint es la **época 22**, con `top1_acc=0.99784`; la evaluación
independiente de `best.pt` da `0.99784` en val real, que coincide a 5 decimales
con el CSV de entrenamiento. La diferencia de 5 imágenes es solo la diferencia
entre la mejor época y la última, no un error de medición. Las métricas de la sección 7 son las de la evaluación
independiente.

La corrida reportada es la **versión 1** del kernel (push 14:32). Después se
agregaron al notebook tres cambios menores que no cambian las métricas de los
conjuntos completos: limpieza de `ERROR.txt` al iniciar, borrado del `best.onnx`
duplicado y balanced accuracy calculada solo sobre clases con soporte. No se
reentrenó para evitar un segundo gasto de GPU.

## 6. Comandos y códigos de salida

| Fecha | Comando | Exit |
|---|---|---:|
| 2026-12-08 14:32 | `kaggle kernels push -p training/classifier/kernel` | 0 |
| 2026-12-08 14:32 | `kaggle kernels status juandavid03/acompana-clasificador-billetes` | 0 (`RUNNING`) |
| 2026-12-08 16:56 | `kaggle kernels status ...` | 0 (`COMPLETE`) |
| 2026-12-08 16:57 | `/home/juan-david/.espressif/tools/python/v5.4.4/venv/bin/python training/classifier/extract_remote_artifacts.py` | 0 |
| 2026-12-08 16:58 | `.venv/bin/python training/classifier/verify_onnx.py` | 0 |
| 2026-12-08 16:58 | `python3 training/classifier/render_metrics.py` | 0 |
| 2026-12-08 16:58 | `python3 training/classifier/analyze_distance.py` | 0 |

Kernel: https://www.kaggle.com/code/juandavid03/acompana-clasificador-billetes

**Nota de descarga:** el primer poller salió con código 3 porque Kaggle empaquetó
todo `/kaggle/working` (incluidos ~120.000 recortes) en un único
`_output_.zip` de 2,614 GB. Se resolvió con `extract_remote_artifacts.py`, que
lee el directorio central del zip por HTTP Range y descarga solo `artifacts/`
(20 entradas, 16,1 MB extraídos; se eliminó el `best.onnx` duplicado). No se
descargaron los recortes intermedios.

## 7. Métricas

Se reportan accuracy global, accuracy balanceada (media del recall por clase),
recall por clase y matriz de confusión en validación y test, en orientación real
y rotados 90°/270°. Las cifras salen de `artifacts/metrics.json` y de
`artifacts/metrics_tables.md`; no se inventan.

### 7.1 Resumen

| Conjunto | n | Accuracy | Balanced accuracy | Top-3 | Macro F1 |
|---|---:|---:|---:|---:|---:|
| val real | 2.316 | 0,99784 | 0,99807 | 1,00000 | 0,99261 |
| val 90° | 2.316 | 0,99611 | 0,99661 | 1,00000 | 0,99116 |
| val 270° | 2.316 | 0,99698 | 0,99729 | 1,00000 | 0,99186 |
| val vertical (90+270) | 4.632 | 0,99655 | 0,99695 | 1,00000 | 0,99151 |
| **test real** | **2.423** | **0,99587** | **0,99613** | **0,99917** | **0,99600** |
| test 90° | 2.423 | 0,99752 | 0,99771 | 0,99959 | 0,99770 |
| test 270° | 2.423 | 0,99752 | 0,99767 | 0,99876 | 0,99771 |
| **test vertical (90+270)** | **4.846** | **0,99752** | **0,99769** | **0,99917** | **0,99770** |

Errores absolutos: **10/2.423** en test real y **12/4.846** en test vertical.

### 7.2 Recall por clase

| Denominación | Soporte test | Recall test real | Recall test vertical | Precisión test real | Soporte val | Recall val real |
|---|---:|---:|---:|---:|---:|---:|
| 100.000 | 409 | 0,9976 | 0,9988 | 1,0000 | 361 | 1,0000 |
| 5.000 | 360 | **0,9778** | **0,9875** | 0,9944 | 368 | 0,9946 |
| 50.000 | 540 | 1,0000 | 1,0000 | 1,0000 | 444 | 1,0000 |
| 10.000 | 410 | 0,9976 | 0,9976 | 1,0000 | 405 | 1,0000 |
| 2.000 | 306 | 1,0000 | 1,0000 | 0,9903 | 398 | 0,9950 |
| 20.000 | 374 | 1,0000 | 1,0000 | 0,9868 | 328 | 0,9970 |
| 1.000 | 24 | 1,0000 | 1,0000 | 1,0000 | 12 | 1,0000 |

La clase 1.000 obtiene 24/24 en test, pero su soporte es pequeño y su precisión
en validación es 0,923 (un falso positivo sobre 12 imágenes). El recall de
5.000 es el más bajo: 352/360 en real y 711/720 en vertical.

### 7.3 Matriz de confusión — val real

Filas = real, columnas = predicho, orden 100.000, 5.000, 50.000, 10.000, 2.000, 20.000, 1.000.

| real \ predicho | 100.000 | 5.000 | 50.000 | 10.000 | 2.000 | 20.000 | 1.000 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **100.000** | 361 | 0 | 0 | 0 | 0 | 0 | 0 |
| **5.000** | 0 | 366 | 2 | 0 | 0 | 0 | 0 |
| **50.000** | 0 | 0 | 444 | 0 | 0 | 0 | 0 |
| **10.000** | 0 | 0 | 0 | 405 | 0 | 0 | 0 |
| **2.000** | 0 | 2 | 0 | 0 | 396 | 0 | 0 |
| **20.000** | 0 | 0 | 0 | 0 | 0 | 327 | 1 |
| **1.000** | 0 | 0 | 0 | 0 | 0 | 0 | 12 |

### 7.4 Matriz de confusión — test real

| real \ predicho | 100.000 | 5.000 | 50.000 | 10.000 | 2.000 | 20.000 | 1.000 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **100.000** | 408 | 1 | 0 | 0 | 0 | 0 | 0 |
| **5.000** | 0 | 352 | 0 | 0 | 3 | 5 | 0 |
| **50.000** | 0 | 0 | 540 | 0 | 0 | 0 | 0 |
| **10.000** | 0 | 1 | 0 | 409 | 0 | 0 | 0 |
| **2.000** | 0 | 0 | 0 | 0 | 306 | 0 | 0 |
| **20.000** | 0 | 0 | 0 | 0 | 0 | 374 | 0 |
| **1.000** | 0 | 0 | 0 | 0 | 0 | 0 | 24 |

### 7.5 Matriz de confusión — test vertical (90° + 270°)

| real \ predicho | 100.000 | 5.000 | 50.000 | 10.000 | 2.000 | 20.000 | 1.000 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **100.000** | 817 | 1 | 0 | 0 | 0 | 0 | 0 |
| **5.000** | 0 | 711 | 0 | 2 | 0 | 7 | 0 |
| **50.000** | 0 | 0 | 1080 | 0 | 0 | 0 | 0 |
| **10.000** | 0 | 2 | 0 | 818 | 0 | 0 | 0 |
| **2.000** | 0 | 0 | 0 | 0 | 612 | 0 | 0 |
| **20.000** | 0 | 0 | 0 | 0 | 0 | 748 | 0 |
| **1.000** | 0 | 0 | 0 | 0 | 0 | 0 | 48 |

## 8. Confusión 5.000 ↔ 20.000 y distancia

### 8.1 Tasas condicionales

| Conjunto | 5.000→20.000 | 20.000→5.000 | Recall 5.000 | Recall 20.000 |
|---|---:|---:|---:|---:|
| val real | 0/368 (0,00 %) | 0/328 (0,00 %) | 0,9946 | 0,9970 |
| val vertical | 0/736 (0,00 %) | 0/656 (0,00 %) | 0,9905 | 0,9970 |
| **test real** | **5/360 (1,39 %)** | **0/374 (0,00 %)** | **0,9778** | **1,0000** |
| **test vertical** | **7/720 (0,97 %)** | **0/748 (0,00 %)** | **0,9875** | **1,0000** |

En esta etapa 2, sobre cajas de etiquetas, la dirección del fallo original del
detector (**20.000 confundido con 5.000**) es 0/374 en test real y 0/748 en
vertical. Queda un residual en la dirección opuesta, **5.000 predicho como
20.000**: 5/360 en real y 7/720 en vertical. Es pequeño, pero no es cero; la
medición end-to-end con cajas del detector no se realizó.

### 8.2 Por tamaño de caja (proxy de distancia)

Análisis post-hoc con `sqrt(w×h)` de la caja **normalizada** por el tamaño de la
imagen (independiente de la resolución de la fuente; menor = más lejos).
`analyze_distance.py` une `test_predictions.csv` con las etiquetas locales;
coincidieron las 2.423 predicciones, sin faltantes.

| Cuartil | Área normalizada | n | Accuracy | 5.000→20.000 | 20.000→5.000 | Vertical nativa |
|---:|---:|---:|---:|---:|---:|---:|
| 1 (más lejos) | 0,181–0,564 | 606 | 0,9901 | 2/235 | 0/57 | 51,3 % |
| 2 | 0,564–0,663 | 606 | 0,9950 | 3/56 | 0/71 | 41,6 % |
| 3 | 0,663–0,757 | 606 | 1,0000 | 0/33 | 0/88 | 41,7 % |
| 4 (más cerca) | 0,757–1,000 | 605 | 0,9983 | 0/36 | 0/158 | 48,9 % |

Los 5 errores 5.000→20.000 se concentran en los dos cuartiles de cajas más
pequeñas: **5/291 = 1,72 %**; en los dos cuartiles de cajas más grandes son
**0/69 = 0 %**. El cuartil 2 solo tiene 56 muestras de 5.000, así que 3 errores
equivale a 5,4 % con incertidumbre amplia. El desglose por píxeles del notebook
(2/249, 3/52, 0/21, 0/38) coincide en la dirección, pero está confundido por la
resolución de las imágenes fuente; por eso se reporta el análisis normalizado.

### 8.3 Por orientación nativa (test real)

| Subconjunto | n | Accuracy | Balanced accuracy | 5.000→20.000 | 20.000→5.000 |
|---|---:|---:|---:|---:|---:|
| Vertical nativa (`h > w`) | 1.112 | 0,9946 | 0,9951 | 3/169 | 0/191 |
| Horizontal nativa | 1.311 | 0,9969 | 0,9970 | 2/191 | 0/183 |

La accuracy en recortes verticales rotados 90°/270° es 0,99752 (test) y
0,99655 val (vertical combinada). La accuracy en recortes verticales nativos del
test real es 0,9946 frente a 0,9969 en horizontales nativos: una diferencia de
0,23 pp, pequeña y con soportes de 1.112 y 1.311. No se observa una caída
específica de billetes verticales.

## 9. ONNX

- Archivo: `artifacts/billetes_classifier.onnx` (6.186.716 bytes, SHA-256 `e790366fdabf345ee23a33f6b32f63b8daf4fd35424d2cbf491537cdf35e5d6a`).
- Opset 17, forma fija, lote 1.
- Entrada: `images` — `[1,3,224,224]`, `tensor(float)`, RGB con división por 255 y **sin media/desviación ImageNet** (Ultralytics `classify_transforms` usa `mean=0`, `std=1`), NCHW.
- Salida: `output0` — `[1,7]`, `tensor(float)`, **softmax ya aplicado** (7 probabilidades que suman 1; no son logits).
- Orden de salida: índice 0 = 100.000; 1 = 5.000; 2 = 50.000; 3 = 10.000; 4 = 2.000; 5 = 20.000; 6 = 1.000. Es el mismo orden del detector; no hay remapeo.
- Metadatos `names` del grafo: `{0: '0_100000', 1: '1_5000', 2: '2_50000', 3: '3_10000', 4: '4_2000', 5: '5_20000', 6: '6_1000'}`.
- Diferencia máxima PyTorch vs ONNX en 16 recortes de validación: **1,19 × 10⁻⁷**.
- `best.pt`: 3.202.301 bytes, SHA-256 `1f07eb8f7db233bf9f7daccb7b34ec032ea571b78b661f59750603c58adf7d4b`.

## 10. Verificación local

Comando: `.venv/bin/python training/classifier/verify_onnx.py` → **exit 0**.

- Detector real sobre `assets/samples/20000.jpg` (640×640): una caja, clase 5
  (20.000), confianza 0,96266, caja normalizada `[0.02558, 0.0, 1.0, 1.0]`.
- Recorte con padding 0,15 y relleno cuadrado a 256×256; luego 224×224 para el ONNX.
- `onnx.checker.check_model`: OK.
- Entrada/salida observadas: `images [1,3,224,224]` → `output0 [1,7]`.
- Predicciones:

| Orientación | Predicción | Confianza | Top-3 |
|---|---|---:|---|
| Real | 20.000 | 0,99955 | 20.000 0,99955 / 50.000 0,00032 / 5.000 0,00008 |
| Rotado 90° | 20.000 | 0,97895 | 20.000 0,97895 / 5.000 0,01560 / 100.000 0,00280 |
| Rotado 270° | 20.000 | 0,99170 | 20.000 0,99170 / 5.000 0,00402 / 50.000 0,00241 |

`prediction_ok=true`: las tres orientaciones predicen 20.000. Los recortes y la
detección se guardaron en `artifacts/sample_20000_crop_{real,rot90,rot270}.png`
y `artifacts/sample_20000_detection.jpg`.

## 11. Limitaciones

- **Solo etapa 2:** la evaluación usa cajas de las etiquetas, no cajas del
  detector. No mide el pipeline completo detector→recorte→clasificador; una caja
  truncada, desplazada o con dos billetes puede degradar la predicción.
- **Residual 5.000→20.000:** 5/360 en test real y 7/720 en vertical, concentrado
  en los recortes más pequeños (5/291 en los dos cuartiles menores). La dirección
  original 20.000→5.000 es 0/374 y 0/748, pero el residual inverso existe y debe
  monitorearse en cámara real.
- **Confusiones menores:** 5.000→2.000 (3/360 real; 0/720 vertical),
  5.000→10.000 (0/360 real; 2/720 vertical), 100.000→5.000 (1/409 real,
  1/818 vertical) y 10.000→5.000 (1/410 real, 2/820 vertical).
- **Clase 1.000:** 24 test y 12 val; 24/24 en test pero intervalo de confianza
  amplio. En val, precisión 0,923 por un falso positivo.
- **Distancia:** el análisis usa `sqrt(área de caja normalizada)` como proxy, no
  una distancia física calibrada. Además, el tamaño de la caja está confundido
  con la denominación (1.000 es físicamente más pequeño).
- **Rotaciones:** los conjuntos 90° y 270° duplican cada muestra; el n vertical
  (4.846) no son 4.846 imágenes independientes. La accuracy vertical es una
  medición de robustez, no un test independiente duplicado.
- **Una sola semilla/run:** no se reportan intervalos de confianza ni
  variabilidad entre semillas.
- **Espejos en train:** se incluyeron por requisito, aunque un billete espejado no
  es una condición física real; no se evaluó su aporte por separado.
- **Test v2:** incluye imágenes nuevas y no es comparable 1:1 con el test de v1.
- **Autenticidad:** el clasificador no verifica falsificaciones; solo denominación.

## 12. Archivos

| Archivo | Descripción |
|---|---|
| `kernel/train_classifier.py` | Fuente canónica del notebook |
| `kernel/acompana-clasificador-billetes.ipynb` | Notebook publicado en Kaggle |
| `kernel/kernel-metadata.json` | Metadatos del kernel (GPU, internet, dataset) |
| `kernel/build_notebook.py` | Regenera el `.ipynb` desde la fuente |
| `artifacts/billetes_classifier.onnx` | Modelo exportado (6.186.716 bytes) |
| `artifacts/best.pt` | Mejor checkpoint PyTorch (3.202.301 bytes) |
| `artifacts/metrics.json` | Métricas completas y matrices |
| `artifacts/metrics_tables.md` | Tablas markdown generadas desde `metrics.json` |
| `artifacts/classes.json` | Orden de clases y contrato de salida |
| `artifacts/RUN_STATUS.json` | Estado final y métricas clave del run |
| `artifacts/train_summary.json` | Épocas, duración y checkpoint |
| `artifacts/train_args.yaml`, `artifacts/train_results.csv` | Hiperparámetros y curva de entrenamiento |
| `artifacts/distance_analysis_normalized.json` | Análisis por área normalizada |
| `artifacts/test_predictions.csv` | 2.423 predicciones de test real |
| `artifacts/onnx_check.json` | Contrato ONNX y comparación PyTorch/ONNX |
| `artifacts/onnx_verification.json` | Verificación local sobre `20000.jpg` |
| `artifacts/confusion_{val_real,test_real,test_vertical}.png` | Matrices de confusión |
| `artifacts/crop_samples.jpg` | Mosaico de recortes de train |
| `artifacts/sample_20000_crop_{real,rot90,rot270}.png` | Recortes de la verificación local |
| `artifacts/sample_20000_detection.jpg` | Caja del detector sobre la muestra |
| `artifacts/extraction_manifest.json` | Hashes de los artefactos extraídos del zip |
| `verify_onnx.py` | Verificador local con el detector real |
| `analyze_distance.py` | Análisis post-hoc por área normalizada |
| `render_metrics.py` | Tablas markdown desde `metrics.json` |
| `extract_remote_artifacts.py` | Extracción selectiva del `_output_.zip` por HTTP Range |
| `download_artifacts.py` | Listado y descarga selectiva de salidas de Kaggle |
| `poll_kaggle.sh` | Poll y descarga de artefactos |
| `kaggle_kernel.log` | Log completo del kernel (2,8 MB) |
| `README.md` | Cómo reproducir el flujo |

## Integración en la app

`app/classifier.py` replica `classify_transforms` de Ultralytics: recorte
cuadrado 256 con relleno 114, resize bilineal a 224, RGB/255 y **sin media ni
desviación ImageNet** (`mean=0`, `std=1`). La versión inicial de
`verify_onnx.py` usaba media/desviación ImageNet y solo acertaba por casualidad
en 20.000; se corrigió. Con el preprocesado correcto, el clasificador integrado
con el detector de una clase acertó 507/507 cajas localizadas en la muestra
end-to-end de 500 imágenes y 91/91 a 0,25× de escala.
