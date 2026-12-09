# Ficha del modelo — YOLO26n v2

> Ficha histórica del detector de siete clases, retirado de la aplicación. Se
> conserva solo como evidencia de la comparación que motivó el pipeline de dos
> etapas. El catálogo vigente está en [`../models.md`](../models.md).

## Resumen

Detector de siete denominaciones de billetes colombianos, entrenado con YOLO26n y Ultralytics 8.4.220. El repositorio incluye el mejor checkpoint PyTorch y su exportación ONNX.

- **Tarea:** detección de objetos.
- **Entrada:** 640 × 640.
- **Parámetros:** 2.536.802.
- **Cómputo reportado:** 6,0434 GFLOPs.
- **Dataset:** `billetes_det_v2`, 14.963 imágenes y 15.452 instancias.
- **Alcance:** localización y denominación; no autenticidad, asesoría financiera ni conteo temporal.

## Artefactos

| Archivo | Bytes | SHA-256 |
|---|---:|---|
| `billetes_yolo26n_best.pt` | 5.458.245 | `7d580192c9db3578164c45bc240b483e4de118985b9daacb493d2c74da603112` |
| `billetes_yolo26n.onnx` | 9.869.948 | `52e3ca2e8f42f15d40d5359bdc42e7927f315f8baacaa4ffa58f832d0a94d171` |

Los hashes coinciden con `train_meta.json` y se comprobaron después de copiar los archivos al repositorio. `args.yaml`, `metrics.json` y `train_meta.json` conservan los metadatos originales.

## Entrenamiento original

| Hiperparámetro | Valor |
|---|---|
| Modelo inicial | `yolo26n.pt` preentrenado |
| Épocas | 50, sin parada temprana |
| Batch | 32 |
| Imagen | 640 |
| Semilla | 42 |
| Modo determinista | Activado |
| Optimizador | `auto` |
| Scheduler | `cos_lr=true` |
| Cierre de mosaic | Últimas 10 épocas |
| Workers | 4 |
| Dispositivo | GPU `0`, Tesla T4 |
| PyTorch | 2.11.0+cu130 |
| Ultralytics | 8.4.220 |
| Duración | 4.913,8 s / 81,9 min |
| Nombre del run | `billetes_yolo26n_e50` |

La exportación ONNX original se generó con opset 17, simplificación y forma fija. La entrada del grafo es `images` con forma `1×3×640×640`; la salida es `output0`.

## Clases

El orden está incorporado en los pesos y debe coincidir con el dataset de evaluación:

```text
0=100000
1=5000
2=50000
3=10000
4=2000
5=20000
6=1000
```

La exportación Roboflow cruda usa otro orden. La correspondencia y el remapeo están documentados en [`training/classifier/REPORT.md`](../../training/classifier/REPORT.md).

## Métricas originales

| Partición | mAP50-95 | mAP50 | Precisión | Recall |
|---|---:|---:|---:|---:|
| Validación | 0,935449 | 0,992255 | 0,986431 | 0,988260 |
| Test | 0,935615 | 0,998458 | 0,996193 | 0,990459 |

Métricas por clase en test:

| Denominación COP | AP50-95 | AP50 |
|---|---:|---:|
| 100.000 | 0,914518 | 0,997821 |
| 5.000 | 0,941124 | 0,993966 |
| 50.000 | 0,980371 | 0,999820 |
| 10.000 | 0,951141 | 1,000000 |
| 2.000 | 0,900680 | 0,999779 |
| 20.000 | 0,947602 | 0,997818 |
| 1.000 | 0,913870 | 1,000000 |

Los tiempos originales de inferencia fueron 4,93 ms/imagen en validación y 4,98 ms/imagen en test dentro del entorno de entrenamiento. No son una promesa de latencia en otro hardware.

## Verificación local de los artefactos

Después de copiarlos al repositorio:

- Se verificaron los hashes de ambos archivos.
- El checkpoint PyTorch cargó con Ultralytics 8.4.220 y completó una inferencia CPU de prueba.
- El grafo ONNX pasó `onnx.checker.check_model`.
- ONNX Runtime 1.32.0 completó una inferencia CPU de la misma imagen.
- Ambos formatos expusieron el orden de clases documentado y produjeron una detección en esa muestra.

**No se repitió localmente la evaluación completa de validación o test.** Las métricas anteriores son las entregadas por el entrenamiento original y no una nueva medición independiente.

## Limitaciones y uso responsable

- No detecta falsificaciones ni debe presentarse como verificador de autenticidad.
- Las métricas globales no demuestran rendimiento uniforme por distancia, ángulo, iluminación u oclusión; faltan esos desgloses.
- Una detección por imagen no equivale a conteo temporal estable de varios billetes ni a manejo confiable de montones cerrados.
- El test de v2 incluye imágenes nuevas y no es directamente comparable con el test de v1.
- El dataset no es necesario para usar el modelo; `billetes_det_v2` se documenta únicamente como procedencia y contexto de las métricas.
- `args.yaml` contiene rutas históricas `/kaggle/...` como evidencia, no rutas que deban copiarse en otro PC.
