# Carril de cuantización — preparación contenida

Prepara el experimento de cuantización mixta para **LFM2.5-1.2B-Instruct** y
**LFM2.5-350M** en la Orange Pi 4A, para que lo ejecute el runner contenido
compartido. Este carril escribió scripts y metadatos fijados; **no** descargó
modelos, compiló, cuantizó, midió, lanzó un servidor ni cambió la placa.

## Invariantes de seguridad

1. **Una sola raíz de escritura:** todo lo que crea este paquete vive bajo
   `~/llama-opt/quant/`. Los únicos otros caminos que toca son entradas de solo
   lectura: `~/models`, `~/qa_bench.py` y las fuentes de `~/llama.cpp`.
2. **Ejecución contenida:** `fetch`, `plan`, `quantize` y el arnés de benchmark
   se niegan a correr salvo que `LLAMA_OPT_CONTAINER` esté definido y su texto
   exacto aparezca en `/proc/self/cgroup`. `inspect` y `status` son de solo
   lectura y pueden correr sin eso.
3. **Herramientas fuera de las fuentes:** los binarios vienen de
   `~/llama-opt/builds/tools/bin/`. Nunca se compila dentro del árbol de fuentes
   de solo lectura.
4. **Entradas y resultados inmutables:** ningún modelo, candidato o reporte se
   sobrescribe, mueve o borra. Una salida existente se valida y se omite.
5. **Fallar cerrado:** un hash que no coincide, un dry-run fallido, OOM, un
   histograma de tensores inesperado o una desviación de tamaño detienen toda la
   ejecución para inspección. No hay reintento, ni borrar-y-reintentar, ni
   respaldo de contexto en ningún script.
6. **Nivel 1 por defecto:** solo cinco candidatos por modelo, salvo que se
   aporte evidencia de nivel 2 de forma explícita.
7. Sin escalada de privilegios, sin cambios de política de cpufreq, sin matar
   procesos por nombre, sin cambios de ciclo de vida de servicios.

```text
scripts/optimization/quant/
├── manifest.json       URLs fijadas + sha256 + tamaños, niveles, presupuestos,
│                       preflight, puertas
├── quant_runner.py     fetch / verify / inspect / plan / quantize / status
├── longctx_check.py    sonda de recuperación de aguja contra una sesión del runner
├── quality_gate.md     protocolo de QA + contexto largo + perplejidad
└── README.md           este archivo
```

---

## 1. Verificado durante la preparación (2026-12-06)

| Hecho | Evidencia |
|---|---|
| `LFM2.5-1.2B-Instruct-QAD-Q4_0.gguf` = 695.755.488 B, sha256 `bb741ebb…` | Metadatos LFS de HF en `LiquidAI/LFM2.5-1.2B-Instruct-GGUF@8ed2880`; coincide con `qad/provenance.json` |
| `LFM2.5-350M-QAD-Q4_0.gguf` = 219.312.832 B, sha256 `3d10b6ab…` | Igual, `@657e078`; coincide con su `provenance.json` |
| Las fuentes BF16 son GGUFs de 16 bits reales | Lectura de 8 MiB del encabezado: 148 tensores, `BF16=93, F32=55`, embeddings atados (sin `output.weight`) |
| Los Q4_0 oficiales son `Q4_0=92, Q6_K=1, F32=55` | Volcado de encabezado de los dos archivos que ya están en `~/models` |
| Los archivos QAD tienen **el mismo** layout de tensores | Lectura de 8 MiB del encabezado; solo cambian los pesos, así que QAD vs Q4_0 es una comparación equivalente |
| La cabeza atada se sube a Q6_K por defecto para Q4_0/IQ4_NL/Q3_K_* | `src/llama-quant.cpp`, commit `56354d9` |
| `--pure Q4_0` también deja la cabeza atada en Q4_0 | Mismo archivo: `params->pure` omite las reglas de mezcla |
| `--tensor-type` es una regex sobre el nombre en minúsculas | `tensor_type_override_for()` |
| `--dry-run` imprime `quant size = X MiB (Y BPW)` y no escribe nada | `src/llama-quant.cpp` |
| `--max-buffer-size` vale 8192 MiB por defecto → inseguro en 4 GB | `tools/quantize/quantize.cpp` |
| El repack ARM cubre Q4_0, Q4_K, Q5_K, Q6_K, Q2_K, **IQ4_NL**, MXFP4, Q8_0 — **no Q3_K** | `ggml/src/ggml-cpu/repack.cpp` |
| `llama-quantize` / `llama-perplexity` **no están compilados** | La salida del build existente solo tiene `llama-bench`, `llama-cli`, `llama-server` |
| Placa: ~15,34 GB libres, 3,76 GiB de RAM, 8× Cortex-A55 | `df -B1`, `free -m` |

Consecuencias incorporadas al conjunto de candidatos:

- **QAD es solo descarga.** Su fuente FP32 (4,68 GB) no cabe en la placa y Liquid
  no publica resultados que no sean Q4_0 para él.
- **Q3_K puede ser más lento, no más rápido.** Menos bytes (3,4 vs 4,5 bpw) pero
  sin ruta GEMV repackeada en este commit. Por eso es nivel 2.
- **La cabeza atada Q6_K cuesta 34,7 MiB (1.2B) / 17,3 MiB (350M).** `--pure` la
  elimina sin salir de la ruta rápida Q4_0.

---

## 2. Conjunto de candidatos y niveles

| id | nivel | bytes 1.2B | bytes 350M | idea |
|---|---:|---:|---:|---|
| `qad-q4_0` (descarga) | 1 | 695.755.488 | 219.312.832 | destilado mientras se cuantizaba; referencia a superar |
| `q4_0-hq6k` | 1 | 695.751.488 | 219.309.792 | control: receta oficial desde BF16, cabeza Q6_K por defecto |
| `q4_0-pure` | 1 | 661.148.480 | 202.008.288 | `--pure`, cabeza en Q4_0 |
| `iq4_nl-hq6k` | 1 | 695.751.488 | 219.309.792 | codebook no lineal con el mismo bpw |
| `mixed-ffn-q3k` | 1 | 588.796.736 | 189.228.768 | FFN `Q3_K`, resto Q4_0, cabeza Q6_K |
| `q3_k_m-hq6k` | **2** | ~600–660 MB | ~185–210 MB | mezcla Q3_K_M de llama.cpp |
| `q3_k_s-hq6k` | **2** | ~550–620 MB | ~170–195 MB | variante creíble más pequeña |

El nivel 2 es **condicional**: solo puede correr cuando `mixed-ffn-q3k` muestra,
en el mismo modelo, una ganancia de decodificación de al menos `1,05×` **y**
`quality_pass: true`. El runner exige un archivo JSON de evidencia
(`--tier2-evidence`) y se niega si no está. La ejecución por defecto nunca toca
el nivel 2.

El argv exacto vive en `manifest.json` (`candidates[].argv`); el runner sustituye
`{src}` / `{out}`.

---

## 3. Ejecución

### 3.1 Requisito del orquestador: compilar herramientas fuera de las fuentes

Solo el orquestador principal hace esto, una vez, dentro del contenedor:

```bash
cmake -S ~/llama.cpp -B ~/llama-opt/builds/tools \
  -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DGGML_OPENMP=ON \
  -DGGML_LTO=OFF -DGGML_CPU_KLEIDIAI=OFF -DLLAMA_BUILD_TESTS=OFF
cmake --build ~/llama-opt/builds/tools --target llama-quantize llama-perplexity -j2
```

El árbol de fuentes queda de solo lectura; todos los artefactos caen en
`~/llama-opt/builds/tools`. El runner rechaza un `--quantize-bin` que resuelva
dentro de `~/llama.cpp`.

### 3.2 Copiar el paquete una vez

```bash
scp -r scripts/optimization/quant david@orange-server:~/llama-opt/quant/tools
```

`quant_runner.py` lee `manifest.json` junto a sí mismo.

### 3.3 Ejecutar dentro del contenedor

El runner exporta `LLAMA_OPT_CONTAINER` (su propio marcador de contenedor) antes
de invocar cualquier cosa:

```bash
cd ~/llama-opt/quant/tools

python3 quant_runner.py fetch                 # entradas de nivel 1, verificadas por sha256
python3 quant_runner.py verify
python3 quant_runner.py plan                  # dry-runs, no escribe nada pesado
python3 quant_runner.py quantize --confirm --model lfm25-1.2b
python3 quant_runner.py quantize --confirm --model lfm25-350m
python3 quant_runner.py status
```

Nivel 2, solo con evidencia:

```bash
python3 quant_runner.py quantize --confirm --tier 2 \
  --tier2-evidence ~/llama-opt/quant/quality/tier2-evidence.json
```

Valores por defecto: `--threads 2`, `--max-buffer-mib 256`, un candidato a la
vez. El orquestador puede subirlos solo tras ejecuciones seguras medidas; este
paquete no necesita cambiar para eso.

Filtros útiles: `--only qad-1.2b` (fetch), `--only q4_0-pure` (plan/quantize),
`--root` (debe quedarse bajo `~/llama-opt/quant`).

Códigos de salida: `0` ok, `3` falta un requisito, `4` hash no coincide, `5`
guarda de disco/inodos, `7` falló la cuantización, `8` la fuente no es de 16
bits, `9` ya hay otra cuantización corriendo, `10` guarda de contenedor, `11`
preflight, `12` evidencia de nivel 2, `13` salida inesperada, `14` OOM.

### 3.4 Preflight por candidato (obligatorio, no consultivo)

Antes de cada candidato el runner exige: unidades protegidas activas; ningún
`llama-server` / `llama-cli` / `llama-bench` / `llama-perplexity` /
`llama-quantize` / proceso de build corriendo; toda zona térmica legible por
debajo de **80 °C**; al menos 2 GiB de `MemAvailable`; margen de disco e inodos
con 2 GiB de reserva. Cualquier fallo aborta la ejecución.

---

## 4. Presupuesto de disco

| elemento | bytes | GiB |
|---|---:|---:|
| Fuentes BF16 (ambos modelos) | 3.054.811.680 | 2,85 |
| Candidatos nivel 1 (10 archivos) | 4.386.373.152 | 4,09 |
| **Total nivel 1** | **7.441.184.832** | **6,93** |
| Extra nivel 2 (4 archivos) | 1.744.000.000 | 1,62 |
| Total nivel 1+2 | 9.185.184.832 | 8,55 |
| Libre al preparar | 15.339.454.464 | 14,29 |
| Reserva durante la ejecución | 2.147.483.648 | 2,00 |
| Margen tras nivel 1 | 5.751.121.984 | 5,36 |
| Margen tras nivel 2 | 4.007.121.984 | 3,73 |

El runner comprueba `need + 2 GiB` y el piso de inodos antes de cada escritura.
Aborta en lugar de llenar la tarjeta. Nada se poda automáticamente: fuentes y
resultados quedan hasta que una persona decida lo contrario.

---

## 5. Puerta de calidad

Protocolo completo y contrato de sesión: `quality_gate.md`. Resumen:

1. **QA** — `~/qa_bench.py`, 10 preguntas fijas, temp 0. Puerta: sin ERROR,
   `≥ baseline − 1`, categorías críticas intactas.
2. **Contexto largo** — `longctx_check.py` mediante la sesión del runner, 4K/8K,
   profundidades 10/50/90. Puerta: `≥ 5/6` más la sonda de 8K a profundidad
   media (1.2B); no más de una sonda peor que la línea base (350M).
3. **Perplejidad** — `llama-perplexity -f pg1342.txt -c 512 --chunks 8`. Puerta:
   `ΔPPL ≤ +2 %`; revisar hasta `+5 %`; rechazar por encima.

Líneas base de referencia del 2026-12-06 (volver a medir en la misma sesión):
1.2B Q4_0 = **8/10**, 350M Q4_0 = **5/10**.

---

## 6. Lo que este carril NO ejecutó

- Ninguna descarga de modelo, build, cuantización, servidor, benchmark ni
  perplejidad.
- Ningún cambio de configuración de la placa, escalada de privilegios ni
  servicio tocado.
- Ningún borrado, movimiento o sobrescritura de modelo, candidato o resultado.

Trabajo local realmente hecho (solo lectura o solo metadatos):

| comando | estado |
|---|---|
| `ssh david@orange-server hostname/free/df/ls` | 0 |
| Volcado de encabezado GGUF de los dos Q4_0 en la placa (solo encabezado, por ssh) | 0 |
| API/tree/README/provenance JSON de Hugging Face | HTTP 200 |
| Lectura de 8 MiB de cada encabezado BF16 y QAD | HTTP 200 |
| `curl` de `pg1342.txt` (772.386 B) para el pin sha256 | HTTP 200 |
| `python3 -m py_compile` en ambos scripts | 0 |
| Chequeo unitario local de carga de corpus, inserción de aguja y coincidencia | 0 |

---

## 7. Entrega

- **Este carril (hecho):** scripts, manifiesto, hashes fijados, niveles,
  preflight y guardas de contenedor, protocolo de calidad y contrato de sesión.
- **Orquestador principal:** compilar las herramientas fuera de las fuentes,
  copiar el paquete, correr `fetch → verify → plan → quantize` dentro del
  contenedor, luego la puerta de calidad con el runner contenido, y entregar los
  sobrevivientes al carril de benchmark.
- **Carril de benchmark:** A/B de decodificación/prefill, experimentos de KV y
  comando final del servidor por modelo.
