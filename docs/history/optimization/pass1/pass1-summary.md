# Resumen de la pasada 1 — 20261207T052943Z-2049682

**Estado:** `aborted` (código de salida 4, motivo `thermal_emergency`)

Completitud de datos: **42/42 puntos obligatorios** y 3/18 puntos opcionales.

Generado el 2026-12-07T06:28:26 UTC desde
`/home/david/llama-opt/results/pass1/20261207T052943Z-2049682`.

## Procedencia

| elemento | antes | después |
|---|---|---|
| git_head | `56354d960f6da37d0de1d52f3cc5254b24298423` | `56354d960f6da37d0de1d52f3cc5254b24298423` |
| git_describe | `56354d9` | `56354d9` |
| entradas sucias de git | `0` | `0` |
| bin_llama_bench | `8c292478ebfc9cb5…` | `8c292478ebfc9cb5…` |
| bin_libllama | `4d8defc16265b299…` | `4d8defc16265b299…` |
| bin_libggml_cpu | `4e97fcd1f08c5930…` | `4e97fcd1f08c5930…` |
| modelo grande | `2ea801949d760cdf…` | `2ea801949d760cdf…` |
| modelo pequeño | `85e32858daafad55…` | `85e32858daafad55…` |

Build de llama-bench: `version: 1.1.1-dev (build 1, commit 56354d9) built with GNU 12.2.0 for Linux aarch64`

## Envolvente térmica, de memoria y de frecuencia (ondemand, solo lectura)

- **Faltan muestras de temperatura.**
- Los gobernadores nunca se escribieron; los valores de arriba son muestras de
  `scaling_cur_freq`.

## Benchmark de memoria (membench, gcc -O3)

El tamaño del conjunto de trabajo es la huella total: `read` es un arreglo;
`triad` son tres arreglos de N/3 cada uno (`a = b + 1.5*c`). Cada repetición
mueve al menos `--min-rep-ms` de tráfico, de modo que los efectos de caché se
amortizan.

### Conjunto de trabajo de 256 MiB

| hilos | lectura GB/s (mediana) | triad GB/s (mediana) |
|---|---|---|
| 1 | 4,91 | 5,17 |
| 2 | 5,96 | 6,05 |
| 3 | 5,91 | 5,76 |
| 4 | 5,93 | 5,62 |
| 5 | 6,96 | 5,68 |
| 6 | 6,79 | 5,55 |
| 7 | 6,68 | 5,46 |
| 8 | 6,58 | 5,39 |

### Conjunto de trabajo de 768 MiB

| hilos | lectura GB/s (mediana) | triad GB/s (mediana) |
|---|---|---|
| 1 | 4,99 | 4,50 |
| 2 | 5,92 | 6,09 |
| 3 | 5,87 | 5,94 |
| 4 | 5,92 | 5,79 |
| 5 | 6,96 | 5,91 |
| 6 | 6,74 | 5,81 |
| 7 | 6,68 | 5,69 |
| 8 | 6,56 | 5,64 |

## Líneas base de llama-bench (LFM2.5, Q4_0, t=6 fijo)

Cada punto de profundidad es una invocación de llama-bench con
`-p 0 -n 512 -d D -t 6 -ctk f16 -ctv f16 --repack 1 -lm auto -fa auto -r 5 -o jsonl -oe jsonl`:
solo generación, con el prefill de profundidad pagado una vez y el estado de la
secuencia restaurado para las repeticiones posteriores. `pp512` es una
invocación aparte (`-p 512 -n 0 -d 0`). llama-bench no emite `n_ctx`; el arnés
calcula `n_ctx = n_prompt + n_gen + n_depth` a partir de los campos registrados y
el validador comprueba el triple exacto por punto.

| modelo | punto | n_ctx | pp t/s | tg t/s | profundidad | repack | fa | load | hilos |
|---|---|---|---|---|---|---|---|---|---|
| 1.2B | d0 | 512 | - | 8,11 | 0 | 1 | -1 | auto | 6 |
| 1.2B | 4k | 4096 | - | 5,06 | 3584 | 1 | -1 | auto | 6 |
| 1.2B | 8k | 8192 | - | 3,67 | 7680 | 1 | -1 | auto | 6 |
| 1.2B | pp512 | 512 | 41,55 | - | 0 | 1 | -1 | auto | 6 |
| 350M | d0 | 512 | - | 23,30 | 0 | 1 | -1 | auto | 6 |
| 350M | 4k | 4096 | - | 13,12 | 3584 | 1 | -1 | auto | 6 |
| 350M | 8k | 8192 | - | 8,26 | 7680 | 1 | -1 | auto | 6 |
| 350M | pp512 | 512 | 132,77 | - | 0 | 1 | -1 | auto | 6 |

## Barrido de hilos y afinidad (profundidad 0, n=128, r=3)

| modelo | configuración | hilos | cpu_mask | estricto | pp128 t/s | tg128 t/s |
|---|---|---|---|---|---|---|
| 1.2B | t4-0xf0-s1 | 4 | 0xf0 | 1 | 37,74 | 7,20 |
| 1.2B | t5-0xf8-s1 | 5 | 0xf8 | 1 | 36,56 | 8,11 |
| 1.2B | t6-0xfc-s1 | 6 | 0xfc | 1 | 42,49 | 8,43 |

## Sanidad de repack (pp512 / tg128, r=3)

_Sin datos de repack completos (bloque opcional, puede haberse omitido)._

## Datos faltantes o fallidos

| bloque | punto | estado | peso | motivo |
|---|---|---|---|---|
| thread_screen | scr:1.2b:t7-0xfe-s1 | abortado | opcional | emergency=thermal_emergency |
| thread_screen | scr:1.2b:t8-0xff-s1 | no iniciado | opcional | - |
| thread_screen | scr:1.2b:t6-auto-s0 | no iniciado | opcional | - |
| thread_screen | scr:1.2b:t6-0xfc-s0 | no iniciado | opcional | - |
| thread_screen | scr:350m:t4-0xf0-s1 | no iniciado | opcional | - |
| thread_screen | scr:350m:t5-0xf8-s1 | no iniciado | opcional | - |
| thread_screen | scr:350m:t6-0xfc-s1 | no iniciado | opcional | - |
| thread_screen | scr:350m:t7-0xfe-s1 | no iniciado | opcional | - |
| thread_screen | scr:350m:t8-0xff-s1 | no iniciado | opcional | - |
| thread_screen | scr:350m:t6-auto-s0 | no iniciado | opcional | - |
| thread_screen | scr:350m:t6-0xfc-s0 | no iniciado | opcional | - |
| repack_sanity | rpk:1.2b:repack0 | no iniciado | opcional | - |
| repack_sanity | rpk:1.2b:repack1 | no iniciado | opcional | - |
| repack_sanity | rpk:350m:repack0 | no iniciado | opcional | - |
| repack_sanity | rpk:350m:repack1 | no iniciado | opcional | - |

## Artefactos crudos

- Directorio de ejecución:
  `/home/david/llama-opt/results/pass1/20261207T052943Z-2049682`
- JSONL:
  `/home/david/llama-opt/results/pass1/20261207T052943Z-2049682/raw/llama-bench`,
  `/home/david/llama-opt/results/pass1/20261207T052943Z-2049682/raw/membench`
- Comandos y estado de salida:
  `/home/david/llama-opt/results/pass1/20261207T052943Z-2049682/commands.tsv`
- Muestras de salud y recursos:
  `/home/david/llama-opt/results/pass1/20261207T052943Z-2049682/resources.tsv`,
  `/home/david/llama-opt/results/pass1/20261207T052943Z-2049682/health.log`
- Inventario:
  `/home/david/llama-opt/results/pass1/20261207T052943Z-2049682/inventory.before.tsv`,
  `/home/david/llama-opt/results/pass1/20261207T052943Z-2049682/inventory.after.tsv`
