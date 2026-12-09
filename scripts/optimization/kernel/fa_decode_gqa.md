# Experimento de kernel: flash-attention de un token consciente de GQA (CPU)

Objetivo: `ggml/src/ggml-cpu/ops.cpp`,
`ggml_compute_forward_flash_attn_ext_f16`, ruta de decodificación split-KV
(`use_split_kv_path`, línea ~9582) en llama.cpp `56354d9`.

## Evidencia que lo motiva (pasada 1)

A 8K, el contexto añade 149 ms/token (1.2B) y 78 ms (350M). El streaming de KV
explica ~16 ms. El tiempo añadido escala con las cabezas de consulta (32 vs 16),
no con las cabezas KV (8 en ambos), así que el trabajo es por (cabeza de
consulta, posición KV).

## Qué hace el código actual por token generado

Para cada capa de atención (6) y cada **cabeza de consulta** (32 o 16), cada hilo
recorre su trozo de KV y por posición:

1. `kq_vec_dot` (F16, 64 elementos) — llamada a función, 4 acumuladores, reduce;
2. `expf` escalar más una rama sobre el máximo en curso (puede reescalar 64
   flotantes);
3. `ggml_vec_mad_f16_f32` (64 elementos) — llamada a función, conversión
   F16→F32, FMA, escritura al acumulador.

Las cabezas de consulta que comparten una cabeza KV (ratio GQA 4 en 1.2B, 2 en
350M) vuelven a cargar y reconvertir las mismas filas K y V por separado.

## Cambio propuesto (acotado, solo decodificación)

Dentro de la ruta split-KV, cuando `neq1 == 1`, `DK == DV == 64`, K/V son F16 y
`neq2 % nek2 == 0`, procesar **todas las cabezas de consulta de una cabeza KV
juntas** para cada posición KV:

- cargar la fila K una vez (8 × `vld1q_f16`), calcular `g = neq2/nek2` productos
  punto contra las `g` consultas F16 preconveridas en registros;
- por cabeza: actualización de softmax en línea (mantener `expf`, es una porción
  pequeña);
- cargar la fila V una vez, convertirla a F32 una vez, FMA en los `g`
  acumuladores.

Esto elimina `g-1` cargas+conversiones de K/V por posición y el coste de llamada
a función por posición. La salida, el chunking y `reduce_partials` quedan
iguales, así que el comportamiento de hilos es idéntico.

## Puerta de corrección

- `test-backend-ops -o FLASH_ATTN_EXT` en el build parcheado debe pasar (NMSE
  contra la referencia); compilarlo solo en el árbol del experimento.
- Generación greedy idéntica en tokens frente al build de producción con un
  prompt fijo de 8K (permitiendo solo diferencias de orden de coma flotante si
  las hay; revisar la diferencia máxima absoluta de logits en vez de tokens si
  divergen tarde).

## Puerta de velocidad

- A/B intercalado contra `ctl` en d0 y d8064 para ambos modelos, n_gen=128, r=3,
  mismas reglas de enfriamiento que la pasada 2.
- Aceptar solo si la decodificación a 8K mejora ≥ 5 % y d0 no empeora más de 1 %.

## Alcance

Worktree/build separado bajo `~/llama-opt/builds/fa-gqa` a partir de una copia
de las fuentes en `56354d9`. El árbol y el build de producción nunca se
modifican.
