# Pasada 3: kernel flash-attention GQA y KV q4_0 en el build noomp

Ejecución `20261207T122238Z-2309294`, contenida (`llama-opt-pass3.service`),
gobernador `ondemand`. **12/12 puntos válidos**, pico de 85,0 °C (en el umbral de
la guarda, no por encima). Datos crudos:
`docs/history/optimization/pass3/`.

Control (`ctl`) = build noomp (`GGML_OPENMP=OFF`), `-t 6 -fa on`, KV F16.
`fagqa` = el mismo build noomp más el kernel de decodificación agrupado por GQA
(`scripts/optimization/kernel/`), KV F16. Puntos: solo generación, n_gen 64,
r 2; 8K es exactamente 8128 + 64 = 8192.

## Resultados (mediana en tok/s)

| Modelo | Variante | Contexto | ctl | variante | ratio |
|---|---|---|---:|---:|---:|
| 1.2B | **fagqa** | **8K** | 3,93 | **5,21** | **1,326** |
| 1.2B | fagqa | d0 | 8,67 | 8,57 | 0,988 |
| 1.2B | KV q4_0 | 8K | 3,92 | 4,34 | 1,106 |
| 350M | **fagqa** | **8K** | 9,20 | **11,30** | **1,228** |
| 350M | fagqa | d0 | 25,89 | 25,92 | 1,001 |
| 350M | KV q4_0 | 8K | 9,26 | 10,48 | 1,131 |

## Lectura

1. **El kernel es la mayor ganancia individual a 8K de todo el esfuerzo**: +33 %
   en el 1.2B y +23 % en el 350M, por cargar cada fila K/V una vez por grupo GQA
   en lugar de una vez por cabeza de consulta. La ganancia escala con el ratio
   GQA (4 para el 1.2B, 2 para el 350M), como predijo la prueba independiente.
2. **Sin coste en contexto corto**: dentro del ruido en d0 (el kernel solo corre
   en la ruta de decodificación split-KV para KV ≥ 512).
3. **Corrección**: `test-backend-ops FLASH_ATTN_EXT` 6073/6073 correctos en el
   build parcheado (`docs/history/optimization/kernel/`); la puerta de calidad
   está en marcha.
4. **KV q4_0 sobre noomp**: +11 % (1.2B) / +13 % (350M) a 8K. Menor que el kernel
   y con riesgo de calidad; la combinación de ambos se evalúa en la puerta de
   calidad (candidatos `qad-q4kv` sobre el build fa-gqa).

## Acumulado a 8K exacto (misma placa, condiciones térmicas sostenidas)

| | 1.2B | 350M |
|---|---:|---:|
| Línea base pasada 1 (build de producción) | 3,67 | 8,26 |
| + build noomp | 3,93 | 9,20 |
| + kernel GQA (KV F16) | **5,21 (+42 %)** | **11,30 (+37 %)** |

El contexto corto se mantiene en el nivel de noomp: 1.2B ~8,6 tok/s (pasada 1:
8,12), 350M ~25,9 tok/s (pasada 1: 23,36).
