# Documentación de Acompaña

Este directorio separa la documentación vigente del producto del material
histórico de investigación. Si buscás cómo funciona la app, empezá a leer por
`architecture.md` y `models.md`.

## Documentación vigente

| Documento | Para qué sirve |
|---|---|
| [`setup.md`](setup.md) | Instalación desde cero en otra PC, dependencias y guía de comandos. |
| [`architecture.md`](architecture.md) | Capas, módulos, API, datos y flujo completo de una llamada. |
| [`models.md`](models.md) | Qué modelo carga cada función, contratos, métricas y límites. |
| [`accessibility.md`](accessibility.md) | Diseño para baja visión, teclado, lector de pantalla, voz y checklist. |
| [`metrics.md`](metrics.md) | Qué se mide, cómo se exporta y cómo evaluar el producto. |
| [`embedded.md`](embedded.md) | Orange Pi/Raspberry Pi, systemd, quiosco, audio y HTTPS. |
| [`qa-results/`](qa-results/) | Evidencia de las sesiones de control de calidad. |

## Material histórico

Estos documentos describen investigaciones y mediciones ya cerradas. Se
conservan como evidencia, pero **no describen el estado actual del producto**.

| Documento | Para qué sirve |
|---|---|
| [`history/README.md`](history/README.md) | Índice del archivo histórico. |
| [`history/orange-pi-4a-hardware.md`](history/orange-pi-4a-hardware.md) | Inventario de la Orange Pi 4A usada en la optimización. |
| [`history/orange-pi-4a-runbook.md`](history/orange-pi-4a-runbook.md) | Acceso y operación de esa placa. |
| [`history/llm-candidates.md`](history/llm-candidates.md) | Comparativa de modelos candidatos para 4 GB de RAM. |
| [`history/legacy-yolo26n-v2.md`](history/legacy-yolo26n-v2.md) | Ficha histórica del detector de siete clases retirado. |
| [`history/optimization/`](history/optimization/) | Mediciones de llama.cpp en la Orange Pi 4A. |

## Reportes de entrenamiento

Los reportes de visión no viven en `docs/`: están junto a los cuadernos y
herramientas que los produjeron.

- `training/TEST_REPORT.md`: métricas finales del detector, el clasificador y la
  distancia.
- `training/RESEARCH.md`: referencia académica y decisiones de diseño.
- `training/detector/REPORT.md`: carril de Kaggle del detector de cajas.
- `training/classifier/REPORT.md`: carril de Kaggle del clasificador.

> Los `.md` dentro de `vendor/`, `models/` y `.venv/` son de terceros o
> artefactos descargados; no forman parte de la documentación del proyecto y no
> se traducen ni se versionan.
