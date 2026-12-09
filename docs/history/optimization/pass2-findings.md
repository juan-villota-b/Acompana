# Pasada 2: A/B de runtime y build en contexto corto y 8K exacto

Dos ejecuciones, ambas contenidas (`llama-opt-pass2.service`), gobernador
`ondemand`. Cada variante corrió justo después de un control con la
configuración de producción a la misma profundidad, con enfriamiento hasta
< 60 °C antes de cada punto.

- Ejecución 1 `20261207T081346Z-2109373`: matriz del 1.2B en d0 (n_gen 128, r 3).
  Abortada por la guarda de 85 °C en `t8` a 8K; 15 puntos válidos.
- Ejecución 2 `20261207T085654Z-2130028`: 1.2B a 8K + 350M en d0/8K (n_gen 64,
  r 2, `t8` excluido a 8K). **30/30 puntos válidos**, pico de 84,3 °C.

Datos crudos: `docs/history/optimization/pass2/`.

Control (`ctl`) = build de producción, `-t 6 -fa auto`, KV F16.

## 8K (n_ctx = 8192 exacto): el objetivo principal

| Variante | 1.2B ctl → var | ratio | 350M ctl → var | ratio |
|---|---:|---:|---:|---:|
| KV `q4_0` (+FA on) | 3,62 → **4,22** | **1,164** | 8,24 → **10,39** | **1,260** |
| Build `GGML_OPENMP=OFF` | 3,62 → 3,92 | 1,085 | 8,18 → 9,21 | 1,127 |
| combinación (noomp + estricto 0xfc) | 3,63 → 3,92 | 1,081 | 8,25 → 9,22 | 1,118 |
| `-C 0xfc` estricto | 3,63 → 3,77 | 1,037 | 8,25 → 8,13 | 0,986 |
| KV `q8_0` (+FA on) | 3,61 → 3,51 | 0,974 | 8,26 → 8,60 | 1,042 |

## Contexto corto

| Variante | 1.2B d0 ratio (n_gen 128) | 350M d0 ratio (n_gen 64) |
|---|---:|---:|
| `GGML_OPENMP=OFF` | **1,032** | **1,070** |
| combinación | — | 1,075 |
| `-C 0xfc` estricto | 0,994 | 0,963 |
| KV q8_0 / q4_0 | 1,003 / 1,000 | 1,005 / 1,006 |
| `-t 8` | 0,986 | — |
| `-fa off` | 0,986 | — |

Los controles son estables: 1.2B d0 8,28–8,37 y 8K 3,61–3,63; 350M d0
24,07–24,16 y 8K 8,18–8,26 (todo dentro de ±1 %).

## Lectura

1. **KV q4_0 es la mayor ganancia individual a 8K: +16 % (1.2B) y +26 % (350M).**
   Reduce a la cuarta parte los bytes que el kernel de atención toca por
   posición frente a F16. La calidad aún no se comprobó: llama.cpp rota el KV
   cuantizado por defecto (PR #21038), pero en ese PR el KV q4_0 degradó a los
   modelos pequeños. Debe pasar la recuperación de contexto largo y la puerta de
   calidad antes de adoptarse.
2. **KV q8_0 no es una palanca de velocidad aquí**: −2,6 % (1.2B), +4,2 %
   (350M). La descuantización de V por fila cuesta casi lo que ahorran las
   lecturas más pequeñas.
3. **El build sin OpenMP es una ganancia gratuita y consistente**: +3 a +7 % en
   d0 y +9 a +13 % a 8K, en ambos modelos. Sin riesgo de calidad.
4. **La fijación estricta deja de ser útil cuando OpenMP está apagado**: la
   combinación iguala a noomp solo. Con OpenMP, la fijación ayudaba al 1.2B a 8K
   (+3,7–4,8 %) pero perjudicaba al 350M (−1,4 % a 8K, −3,7 % en d0). Dejar la
   afinidad al planificador.
5. **Térmica:** todos los puntos a 8K siguen llegando a 83–84 °C. Los puntos
   cortos mantienen el experimento bajo la guarda de 85 °C, pero el uso sostenido
   a 8K hace throttling.

## Configuración recomendada hasta ahora (pendiente de la puerta de calidad)

| | 1.2B 8K | 350M 8K |
|---|---:|---:|
| Línea base pasada 1 (prod, KV F16) | 3,67 | 8,26 |
| Build noomp, KV F16 (sin riesgo de calidad) | ~3,92 (+7 %) | ~9,21 (+12 %) |
| noomp + KV q4_0 (no medidos juntos; puerta pendiente) | siguiente pasada | siguiente pasada |

## Siguiente

1. Medir **noomp + KV q4_0** juntos a 8K, y noomp + q8_0 como referencia.
2. Puerta de calidad para KV q4_0: recuperación de contexto largo a 4K/8K + QA,
   en la misma sesión, contra KV F16.
3. Experimento de kernel de atención (decodificación agrupada por GQA) sobre el
   build noomp: ataca el mismo coste por posición que reduce el KV q4_0.
4. Cuantización de nivel 1 (pesos) y MNN.
