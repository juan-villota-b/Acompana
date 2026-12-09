# Pasada 1: línea base real a 4K/8K y techo de memoria

Ejecución `20261207T052943Z-2049682`, Orange Pi 4A, llama.cpp `56354d9` (build
de producción), gobernador `ondemand`, dentro de `llama-opt-pass1.service`.
Datos crudos: `docs/history/optimization/pass1/20261207T052943Z-2049682/`.

Estado: **los 42 puntos obligatorios quedaron validados**. El barrido opcional
de hilos se detuvo por la guarda de emergencia de 85 °C a 7 hilos; los puntos
t4–t6 son válidos.

## Decodificación en contexto exacto (t=6, KV F16, 512 tokens generados, 5 repeticiones)

| Modelo | d0 (n_ctx 512) | 4K (3584+512) | 8K (7680+512) | pp512 |
|---|---:|---:|---:|---:|
| LFM2.5-1.2B Q4_0 | 8,12 tok/s | 5,08 tok/s | **3,67 tok/s** | 41,5 tok/s |
| LFM2.5-350M Q4_0 | 23,36 tok/s | 13,13 tok/s | **8,26 tok/s** | 132,6 tok/s |

La desviación estándar es menor que 1 % en todos los puntos.

Los “7 tok/s a 8K” que se habían observado antes se midieron con una
conversación corta, casi vacía. Con el contexto realmente lleno, el 1.2B baja a
3,67 tok/s.

## A dónde se va el tiempo

| | 1.2B | 350M |
|---|---:|---:|
| ms/token en d0 | 123,2 | 42,8 |
| ms/token a 8K | 272,5 | 121,1 |
| lo que añade el contexto a 8K | **149,3 ms (55 %)** | **78,3 ms (65 %)** |
| añadido por token de contexto | 19,4 µs | 10,2 µs |
| lectura de KV a 8K (F16) | 94 MB | 94 MB |
| tiempo de leer ese KV a 6 GB/s | 15,7 ms | 15,7 ms |

El coste que depende del contexto es **~10 veces mayor** de lo que explicaría el
tráfico de memoria del KV. La caída a 8K, por tanto, no es un límite de DRAM:
es cómputo de atención en el kernel de flash-attention de CPU.

Evidencia que lo respalda:

- El coste por token de contexto escala con las **cabezas de consulta**, no con
  las cabezas KV: el 1.2B (32 cabezas q) paga 19,4 µs por token de contexto; el
  350M (16 cabezas q) paga 10,2 µs. Las cabezas KV (8) y los bytes de KV son
  idénticos en ambos modelos.
- `ggml_compute_forward_flash_attn_ext_f16` (ruta de un solo token,
  `ops.cpp:9582`) reparte el rango KV entre hilos y, para cada cabeza de
  consulta, ejecuta un bucle escalar de softmax en línea: un `kq_vec_dot` sobre
  64 elementos, un `expf` y un `ggml_vec_mad_f16_f32` por posición KV
  (`ops.cpp:9100-9160`). Las cabezas GQA que comparten una cabeza KV vuelven a
  leer y convertir las mismas filas K/V por separado, y el trabajo está dominado
  por el coste escalar por posición en vectores de 64 elementos.

Este es el principal objetivo de optimización para 4K/8K, por delante de la
cuantización.

## Techo de memoria (membench, mediana en GB/s)

| hilos | 1 | 2 | 4 | 5 | 6 | 8 |
|---|---:|---:|---:|---:|---:|---:|
| lectura 768 MiB | 4,99 | 5,92 | 5,92 | **6,96** | 6,74 | 6,56 |
| triad 768 MiB | 4,50 | **6,09** | 5,79 | 5,91 | 5,81 | 5,64 |

El ancho de banda práctico de lectura es ~6,9 GB/s (72 % del pico teórico de
9,6 GB/s). El 1.2B en d0 ya mueve 5,63 GB/s de pesos (81 % del práctico): queda
poco margen por el lado de los pesos, así que las ganancias en contexto corto
deben venir de mover menos bytes (cuantización), no de kernels más rápidos.

## Barrido de hilos (1.2B, d0, tg128)

| configuración | tg tok/s | pp128 tok/s |
|---|---:|---:|
| t4, CPU4-7 estricto | 7,20 | 37,7 |
| t5, CPU3-7 estricto | 8,13 | 36,6 |
| t6, CPU2-7 estricto | **8,44** | 42,5 |
| t7, CPU1-7 estricto | abortado (85 °C) | 49,5 |

t6 con CPU2–7 estricto es ~4 % más rápido que la línea base t6 sin fijación
(8,12). Hay que confirmarlo en la pasada 2 con régimen térmico estable.

## Térmica: la placa limita la frecuencia bajo carga sostenida

Sonda desde reposo (48 °C), decodificación con 6 hilos, muestreo cada 2 s:

- 70 °C a los ~30 s; 78 °C a los ~80 s.
- A ~79,7 °C el `power_allocator` del kernel (viaje pasivo a 70 °C) baja el
  clúster grande de 1800 a 1680 MHz.
- Durante la pasada 1, el pico por bloque llegó a 85,2 °C y la guarda abortó.

Consecuencias:

1. Las líneas base de la pasada 1 se midieron cerca del borde de throttling, con
   solo ~15 s de enfriamiento entre puntos. Describen operación sostenida, que es
   el caso real, pero las comparaciones A/B necesitan intercalado y registro
   térmico.
2. **La refrigeración es una palanca de rendimiento real.** No hay ventilador ni
   dispositivo hwmon. Un disipador con ventilador mantendría los A55 a reloj
   completo.

## Prioridades de la siguiente pasada (por impacto medido)

1. **Atención en profundidad** (55–65 % del tiempo a 8K):
   - KV `q8_0/q8_0` con flash-attention activa: puede ayudar o perjudicar
     (descuantización de V por fila); medir.
   - Número de hilos para atención: el reparto KV usa todos los hilos; probar t8
     a 8K (los pesos limitados por memoria prefieren 6; la atención limitada por
     cómputo puede preferir 8).
   - Trabajo de kernel: ruta de un solo token consciente de GQA que cargue cada
     fila K/V una vez para todas las cabezas de consulta que la comparten (4
     cabezas q por cabeza KV en 1.2B, 2 en 350M).
2. **Bytes de pesos** para d0/contexto corto: QAD-Q4_0 (calidad), cabeza
   `q4_0-pure`, FFN Q3_K (sin repack ARM en este commit: puede ser más lento).
3. **Build:** A/B de `GGML_OPENMP=OFF`; t6 estricto 0xfc.
4. **Refrigeración:** recomendación de hardware; todos los A/B intercalados.
