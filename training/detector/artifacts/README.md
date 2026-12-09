# Acompaña — detector de cajas (etapa 1)

Detector de una sola clase (`billete`) entrenado con YOLO26n. Localiza billetes
en cualquier orientación; **no clasifica denominación**.

## Entregables

| Archivo | Descripción |
|---|---|
| `billetes_detector.onnx` | ONNX opset 17, entrada `[1,3,640,640]`, salida `[1,300,6]` (`x1,y1,x2,y2,score,class_id`), clase 0 = billete |
| `best.pt` | Checkpoint Ultralytics de la época 46 |
| `metrics.json` | mAP50, mAP50-95, precisión y recall en val/test/rotados |
| `subset_recall.json` | Recall por instancia en vertical, pequeño y rotado, con IC 95 % |
| `eval_tables.md` | Tablas legibles de `subset_recall.json` |
| `comparison.json` | Comparación contra el detector actual de 7 clases en el mismo test |
| `onnx_check.json` | Formas y paridad de la exportación |
| `onnx_local_check.json` | Inferencia local sobre `assets/samples/` |
| `predictions/` | Imágenes anotadas de las dos muestras (solo cajas) |
| `rotation_check.jpg` | QA visual de las cajas rotadas |
| `results.csv`, `results.png`, curvas y matrices | Evidencia del entrenamiento |
| `train_meta.json` | Hiperparámetros, épocas y hashes |

## Contrato ONNX

```text
input  images     float32 [1, 3, 640, 640]
output output0    float32 [1, 300, 6]
row    x1, y1, x2, y2, score, class_id   (píxeles de la entrada 640)
```

Este ONNX es la **etapa 1** del pipeline de dos etapas: `names` es
`{0: 'billete'}` y la denominación la decide el clasificador de la etapa 2. El
detector antiguo de 7 clases ya no forma parte de la aplicación.
