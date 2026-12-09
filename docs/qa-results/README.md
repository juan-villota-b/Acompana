# Resultados de control de calidad

Evidencia de las sesiones de prueba del producto. Los archivos son registros
locales; no se regeneran solos.

## Sesiones del producto

| Archivo | Qué contiene |
|---|---|
| [`20261209-ui-refactor.md`](20261209-ui-refactor.md) | Refactor de las cinco vistas, accesibilidad, capturas y self-test. |
| [`20261209-vad-count.md`](20261209-vad-count.md) | Manos libres con VAD y conteo con `B` + `Enter`. |
| [`20261209/`](20261209/) | Capturas de escritorio y móvil, `health.json`, `metrics-snapshot.json` y `self-test.json`. |

## Comparativas de modelos (histórico)

Estos reportes se generaron con `scripts/qa_bench.py` para elegir el agente. No
son benchmarks del producto actual ni del hardware final.

| Archivo | Modelo |
|---|---|
| [`report-qwen3.5-0.8b-20261206-192313.md`](report-qwen3.5-0.8b-20261206-192313.md) | Qwen3.5 0.8B |
| [`report-qwen3-0.6b-20261206-192722.md`](report-qwen3-0.6b-20261206-192722.md) | Qwen3 0.6B |
| [`report-lfm2.5-1.2b-20261206-192820.md`](report-lfm2.5-1.2b-20261206-192820.md) | LFM2.5-1.2B-Instruct |
| [`report-lfm2.5-350m-20261206-214339.md`](report-lfm2.5-350m-20261206-214339.md) | LFM2.5-350M |

El agente elegido fue LFM2.5-1.2B-Instruct Q4_0. La comparativa de candidatos
está en [`../history/llm-candidates.md`](../history/llm-candidates.md).

## Cómo leer un reporte de QA

Cada reporte lista 10 preguntas fijas con su resultado automático. El
autochequeo es heurístico: un `PASS` no garantiza una buena respuesta y un
`FAIL` puede ser un problema de formato. Leé la respuesta antes de concluir.
