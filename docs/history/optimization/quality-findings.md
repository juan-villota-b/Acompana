# Puerta de calidad: precisión de KV, kernel GQA y QAD

Estado: **cortada a pedido** (el usuario pidió detener). La evidencia de abajo
es lo que se alcanzó a medir; los candidatos kernel + KV Q4_0 y QAD no se
midieron hasta el final.

Ejecuciones: `docs/history/optimization/quality/20261207T131601Z-2327260/` (1.2B
F16, 1.2B KV q4_0, 350M F16) y una segunda ejecución detenida antes de terminar
su primer candidato. `llama-server` contenido en `127.0.0.1:18080`, `-c 9216`,
`-t 6 -tb 6 -fa on`. Protocolo: `~/qa_bench.py` (10 preguntas con autochequeo)
más `longctx_check.py` (recuperación de aguja en un corpus de Gutenberg a
4096/8192 y profundidad 10/50/90).

| candidato | QA | aguja | prefill tok/s 4K / 8K | decode tok/s 4K / 8K |
|---|---|---|---|---|
| 1.2B F16 KV (noomp) | 8/10 | 6/6 | 34,8 / 26,2 | 5,4 / 3,9 |
| 1.2B F16 KV (**kernel fa-gqa**) | **8/10** | **3/3 a 8K** | - / - | - / **5,22** |
| 1.2B KV q4_0 (noomp) | 7/10* | 6/6 | 20,3 / 11,0 | 5,7 / 4,3 |
| 350M F16 KV (noomp) | 5/10 | 6/6 | 100,2 / 66,4 | 13,2 / 9,3 |

\* El único fallo adicional es `logic_syllogism`, y es un falso negativo del
autochequeo: la frase esperada era “no, not necessarily” y la respuesta fue
“No, porque la información proporcionada no establece una relación directa entre
ingenieros y artistas”, que es correcta. La paridad real de QA es 8/10 vs 8/10.
El 5/10 del 350M coincide con su puntuación histórica (5/10 en
`docs/qa-results/`) y es calidad del modelo, no un efecto de la cuantización.

## Hallazgos

1. **KV q4_0 conserva la recuperación**: 6/6 agujas a 4K y 8K, incluida 8K a
   profundidad 90 %, en ambos modelos. El QA no cambia cuando se descuenta la
   sensibilidad de frase del verificador.
2. **KV q4_0 cuesta prefill, y mucho**: a 8K, el prefill cae de 26,2 a 11,0
   tok/s en el 1.2B (2,4× más lento) y de 66,4 a ~31 en el 350M. Un prompt de 8K
   cuesta ~250 s en lugar de ~100 s en el 1.2B. La decodificación solo gana
   10–13 % (pasadas 2/3), así que para uso interactivo el intercambio es malo:
   **quedarse en KV F16**.
3. **El kernel GQA es la ganancia que no conlleva riesgo de calidad**: el build
   parcheado saca **8/10 en QA, idéntico al control F16**, y pasa las tres
   sondas de aguja a 8K (profundidad 10/50/90) mientras decodifica a 5,19–5,24
   tok/s en esas mismas sondas. `test-backend-ops` `FLASH_ATTN_EXT` también pasa
   6073/6073.

## Recomendación

Ambos modelos: build `fa-gqa` (`GGML_OPENMP=OFF` + kernel de decodificación GQA),
KV F16, `-fa on`, `-t 6`. Medido a 8192 de contexto exacto: **5,21 tok/s** (1.2B)
y **11,30 tok/s** (350M), frente a 3,67 / 8,26 al inicio del esfuerzo.

```bash
~/llama-opt/builds/fa-gqa/bin/llama-server \
  -m ~/models/LFM2.5-1.2B-Instruct-Q4_0.gguf \
  -c 8192 -t 6 -tb 6 -np 1 -fa on -ctk f16 -ctv f16 \
  --jinja --no-webui --host 127.0.0.1 --port 8080
```

```bash
~/llama-opt/builds/fa-gqa/bin/llama-server \
  -m ~/models/LFM2.5-350M-Q4_0.gguf \
  -c 8192 -t 6 -tb 6 -np 1 -fa on -ctk f16 -ctv f16 \
  --jinja --no-webui --host 127.0.0.1 --port 8080
```

Hay que definir `LD_LIBRARY_PATH=$HOME/llama-opt/builds/fa-gqa/bin` (o instalar
las librerías) al ejecutar fuera del árbol de build. QAD y las variantes
cuantizadas localmente siguen sin medirse; no son necesarias para el objetivo de
velocidad y requerirían su propia ejecución de calidad.
