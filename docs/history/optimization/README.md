# Optimización LFM2.5 en Orange Pi 4A (histórico)

> Documento histórico. Describe la optimización de llama.cpp en la Orange Pi
> 4A; no es el estado actual del producto ni un benchmark del PC de desarrollo.

Punto de entrada único. Lee esto primero; el resto son evidencias.

## Resultado

| | 8K lleno (n_ctx = 8192) | contexto vacío |
|---|---:|---:|
| LFM2.5-1.2B | **5,21 tok/s** (base 3,67) | ~8,6 tok/s |
| LFM2.5-350M | **11,30 tok/s** (base 8,26) | ~25,9 tok/s |

Configuración adoptada: build `fa-gqa` = llama.cpp `56354d9` con
`GGML_OPENMP=OFF` y el kernel de atención agrupado por GQA, KV F16, `-fa on`,
6 hilos. Nada de cuantizar el KV, ni MNN, ni tocar el gobernador.

## Cómo arrancar

En la placa:

```bash
~/llama-opt/bin/serve.sh 1.2b          # UI en 0.0.0.0:8080
~/llama-opt/bin/serve.sh 350m --api    # API sola, loopback
~/llama-opt/bin/serve.sh 1.2b --print  # ver el comando sin ejecutarlo
```

`scripts/optimization/serve.sh` es la copia canónica en el repositorio.

## Documentos

- `pass1-findings.md` — línea base medida a 4K/8K, roofline, diagnóstico del cuello de botella y térmica.
- `pass2-findings.md` — build, hilos, KV (f16/q8_0/q4_0) y fijación de CPU.
- `pass3-findings.md` — kernel GQA: +33 % (1.2B) y +23 % (350M) a 8K.
- `quality-findings.md` — QA + aguja 4K/8K: el kernel es neutro en calidad; KV q4_0 se descarta por prefill.
- `pass1/`, `pass2/`, `pass3/`, `quality/` — JSONL y manifiestos crudos.
- `kernel/` — build del kernel, parche y evidencia de `test-backend-ops`.

## Estructura en la placa (`~/llama-opt`)

```
README.md       el mismo índice, disponible en la placa
bin/serve.sh    único punto de arranque
builds/fa-gqa   runtime recomendado (úsalo)
builds/noomp    control sin el kernel (solo para A/B)
src/fa-gqa      árbol parcheado, para recompilar
kernel/         aplicador del parche, test numérico, build
results/ logs/  evidencias de cada pasada
quant/          corpus + sonda de contexto largo (la aguja)
mnn/            kit MNN preparado, nunca ejecutado
membench-src/   microbenchmark de ancho de banda
```

No se conservan: modelos QAD (no evaluados), variantes DSpark (medidas y
descartadas), build con OpenMP para cuantizar (ruta abandonada) ni árboles de
build duplicados.
