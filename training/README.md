# Entrenamiento y evaluación de visión

Esta carpeta reúne la investigación, los cuadernos de Kaggle y los reportes que
produjeron los artefactos ONNX de visión. La app no entrena nada en tiempo de
ejecución: solo carga los modelos ya exportados.

## Documentos

| Documento | Qué contiene |
|---|---|
| [`RESEARCH.md`](RESEARCH.md) | Referencia de CopReader (Universidad del Valle) y decisión de pasar a dos etapas. |
| [`TEST_REPORT.md`](TEST_REPORT.md) | Pruebas de integración: contratos ONNX, métricas, distancia y captura real. |
| [`detector/REPORT.md`](detector/REPORT.md) | Carril del detector de cajas de una clase. |
| [`detector/artifacts/README.md`](detector/artifacts/README.md) | Entregables del detector y contrato ONNX. |
| [`classifier/README.md`](classifier/README.md) | Cómo reproducir el clasificador de denominación. |
| [`classifier/REPORT.md`](classifier/REPORT.md) | Carril del clasificador de siete clases. |
| [`classifier/artifacts/README.md`](classifier/artifacts/README.md) | Dataset y artefactos del clasificador. |

## Carpetas

- `detector/`: cuaderno de Kaggle, herramientas de evaluación y artefactos del
  detector de cajas.
- `classifier/`: cuaderno de Kaggle, herramientas de análisis y artefactos del
  clasificador.
- `logs/`: no se usa; los registros de ejecución se ignoran por git.

## Artefactos que consume la app

| Artefacto de entrenamiento | Copia de ejecución |
|---|---|
| `detector/artifacts/billetes_detector.onnx` | `models/vision/billetes_detector.onnx` |
| `classifier/artifacts/billetes_classifier.onnx` | `models/vision/billetes_classifier.onnx` |

`make models` hace esa copia si los archivos existen. Los `.pt`, `.onnx`,
curvas y matrices son evidencia generada: se conservan localmente, pero no se
versionan.

## Reproducir

Cada carril explica sus comandos en su propio `README.md` o `REPORT.md`. Los
comandos usan `kaggle kernels` y rutas de datasets externos; no forman parte del
arranque normal de la app.
