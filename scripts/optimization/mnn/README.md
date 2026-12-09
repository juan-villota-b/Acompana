# Preparación del A/B de MNN — LFM2.5-1.2B-Instruct en Orange Pi 4A

Estado: **preparado, no ejecutado**. Todo esto es un manifiesto más scripts para
una ejecución posterior y desatendida dentro del servicio contenido del
orquestador.

Responsable de validación: **orquestador principal**.

---

## Por qué existe este carril

llama.cpp en el A523 mide ~7 tok/s de decodificación a 8K de contexto. Las
banderas de runtime y el ajuste del compilador están casi agotados, así que la
siguiente palanca creíble es cambiar de motor. MNN publica un build oficial HQQ
de 4 bits de exactamente este modelo, con una ficha que fija el commit del motor
necesario para renderizar correctamente la plantilla de chat.

Este carril responde una pregunta con números: **¿es MNN más rápido que
llama.cpp QAD/Q4_0 en la carga principal de 8K exacto en esta placa, con calidad
comparable y dentro de 4 GB de RAM?**

---

## Modelo de ejecución (obligatorio)

Los tres scripts pesados (`build_mnn.sh`, `run_bench_mnn.sh`,
`run_baseline_llamacpp.sh`) **no deben ejecutarse directamente por SSH**. Cada
uno exige:

- `LLAMA_OPT_CONTAINER` no vacío, y
- que esa cadena exacta esté en `/proc/self/cgroup`.

Si no, salen con **20** antes de hacer trabajo. El lanzador del orquestador es
un servicio transitorio de systemd contenido con MemoryMax, por ejemplo:

```bash
systemd-run --wait --pipe --unit=llama-opt-mnn-screen \
  --uid=david --gid=david \
  --property=MemoryMax=1400M \
  --setenv=LLAMA_OPT_CONTAINER=llama-opt-mnn-screen \
  --working-directory=/home/david/llama-opt/mnn \
  /home/david/llama-opt/mnn/run_bench_mnn.sh
```

La etiqueta de `--unit` y la de `LLAMA_OPT_CONTAINER` deben coincidir. Usá un
servicio (por defecto), no `--scope`, para que la ruta de la unidad exista en el
cgroup. Usá una etiqueta única por intento: systemd rechaza un nombre de unidad
duplicado. `--wait --pipe` hace que `systemd-run` bloquee y propague el estado de
salida del script. Presupuestos sugeridos: build 2600M, screen 1400M, confirmación
8K 2000M; el orquestador es dueño de los valores finales.

**No hay sudo ni flujo de gobernador.** La ejecución desatendida conserva el
gobernador `ondemand` de la placa y solo lo registra. **No hay reintentos
automáticos**: un fallo se inspecciona, no se reinicia.

---

## Hechos verificados (solo lectura, 2026-12-06)

| Hecho | Valor | Cómo se verificó |
|---|---|---|
| Repositorio oficial del modelo | `taobao-mnn/LFM2.5-1.2B-Instruct-MNN` | Ficha de Hugging Face |
| Cuantización | HQQ 4 bits, grupo 64, escalas FP16, cabeza atada | Ficha + `llm_config.json` |
| Revisión del modelo | `b3b3d1db689724e62b68a79f4d03d5c389f915da` | Campo `sha` de la API de HF |
| Descarga total | 663.732.450 B = 633 MiB | `size` por archivo de la API de HF |
| Archivo más grande | `llm.mnn.weight`, 658.786.306 B | Metadatos de blob de HF |
| Commit de motor requerido | `4756b19d51ddeaf0a73bbc9f230dea6d930f442e` | Ficha + API de commits de GitHub |
| PR 5155 | cerrado/mergeado, head == ese commit | API de PR de GitHub |
| Banderas de build | `Release`, `MNN_BUILD_LLM=ON`, `MNN_LOW_MEMORY=ON`, `MNN_SUPPORT_TRANSFORMER_FUSE=ON` | Comando de la ficha |
| Binario de benchmark | `llm_bench`, compilado por defecto con `MNN_LLM_BUILD_DEMO=ON` | CMakeLists del motor y tools |
| Modos de bench de MNN | `-p`, `-pg pp,tg`, `-mmp`, `-qa`, `-fa`, `-r`, `-j` | Ayuda de `llm_bench.cpp` |
| `max_all_tokens` por defecto | **2048**; hay que subirlo para 8K | `llmconfig.hpp` |
| `-fa` de llama-bench | `<on\|off\|auto>` (auto por defecto) | `llama-bench.cpp` master |
| `-pg` de llama-bench | **un único t/s combinado**, no separable | `llama-bench.cpp` master |
| Profundidad de llama-bench | `-d N` llena el KV hasta N y `-n 128` decodifica a esa profundidad | `llama-bench.cpp` master |
| KV por token | 12.288 B (6 capas de atención × 8 cabezas KV × 64 × 2 × 2) | `config.json` del modelo base |
| KV a 8192 / 8320 | ~96,0 / ~97,5 MiB | Aritmética |

Fuentes:

- https://huggingface.co/taobao-mnn/LFM2.5-1.2B-Instruct-MNN
- https://github.com/alibaba/MNN/commit/4756b19d51ddeaf0a73bbc9f230dea6d930f442e
- https://github.com/alibaba/MNN/pull/5155
- https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/llama-bench.cpp

---

## Diseño del benchmark

Todo corre en dos fases para no dar nada por supuesto.

### 1. Barrido (ambos runtimes)

`pp2048 + tg128`, n_ctx 2176, hilos **4, 6 y 8**, una repetición medida después
del calentamiento. Se sabe que la decodificación de llama.cpp va mejor con 6
hilos, así que MNN no puede saltarse el mismo barrido.

### 2. Selección (una regla, aplicada a ambos)

`selected_thread = argmax(decode_tps)`; los empates van al menor número de
hilos. El mejor hilo de prefill se registra por transparencia, pero decide la
decodificación porque es la métrica vinculante. Las tablas completas de 4/6/8
quedan en el reporte para que el lector vea cada condición. MNN y llama.cpp
pueden elegir hilos distintos de forma legítima; eso se declara, no se oculta.

### 3. Confirmación (hilo seleccionado por runtime/modelo)

| Carga | pp | tg | n_ctx | Rol |
|---|---:|---:|---:|---|
| 8K exacto | 7680 | 512 | 8192 | **principal** |
| comparación 8320 | 8192 | 128 | 8320 | secundaria, explícitamente no principal |

Ambas se guardan en directorios separados y se etiquetan en cada archivo de
caso. MNN usa `-pg`; llama.cpp usa `-p pp` para prefill más `-d pp -n tg` para
decodificar a profundidad, siempre con `-fa on`.

### Métricas

prefill tok/s, decode tok/s, TTFT = pp / prefill_tps, RSS pico (`ru_maxrss`),
tiempo de pared, arranque en frío. Muestreo greedy y longitud de salida fija.

---

## Estructura

```text
scripts/optimization/mnn/
├── README.md                     ← este archivo
├── RUNBOOK.md                    ← contrato de ejecución
├── manifest.json                 ← fijaciones, políticas, matriz, códigos de salida
├── lib_preflight.sh              ← puertas de contenedor/térmica/disco/servicio/actividad
├── build_mnn.sh                  ← checkout fijado + build -j1 + verificación
├── download_model.sh             ← curl reanudable + verificación SHA-256
├── run_bench_mnn.sh              ← PHASE=screen | confirm
├── run_baseline_llamacpp.sh      ← PHASE=screen | confirm
├── select_threads.py             ← selection.json a partir del barrido
├── compare_results.py            ← reporte Markdown por fases
├── run_with_rss.py               ← envoltorio de tiempo de pared + RSS pico
├── gen_quality_prompts.py        ← regenera prompts desde qa_bench.py
├── configs/
│   ├── lfm25-1.2b-2k.json        ← max_all_tokens 2304 (barrido)
│   ├── lfm25-1.2b-8k.json        ← max_all_tokens 8448 (ambas cargas de 8K)
│   └── lfm25-1.2b-quality.json   ← system prompt de qa_bench, greedy, tope 300
└── prompts/
    ├── quality_prompts.tsv       ← id<TAB>prompt, 9 casos
    └── quality_prompts.txt       ← un prompt por línea
```

Se espera que los scripts vivan en `~/llama-opt/mnn/` en la placa, junto con
`src/`, `build/`, `models/`, `work/`, `results/` y `logs/`.

---

## Decisiones de diseño

1. **Un motor a la vez.** Dos contextos de 1.2B no caben limpiamente en 3,76 GiB;
   las ejecuciones son separadas y secuenciales.
2. **La contención se demuestra, no se asume.** La comprobación de cgroup falla
   cerrada.
3. **Sin cambios de gobernador.** Solo registro; la placa conserva `ondemand`.
4. **Build con `-j1`.** `-j2` es una anulación deliberada del orquestador
   permitida solo después de un build `-j1` exitoso (centinela
   `build/.jobs1-ok`). Sin reintento automático.
5. **8K es una anulación de configuración, no un rebuild.** `max_all_tokens`
   vive en un `config.json` copiado; el directorio del modelo descargado queda
   intacto.
6. **mmap activo en MNN.** Modo de RSS bajo, más cercano al comportamiento por
   defecto de llama.cpp.
7. **Principal y comparación son cargas distintas.** n_ctx 8192 vs 8320 se
   etiqueta en todas partes y se imprime en secciones separadas del reporte.
8. **Los prompts de calidad se aplanan a una línea.** Los archivos de prompts de
   `llm_demo` son orientados a líneas; los saltos internos se vuelven espacios.
   El contenido es idéntico.
9. **Sin limpieza durante la ejecución.** El runbook no contiene comandos de
   borrado.

---

## Puertas que fallan cerradas

| Código | Puerta |
|---:|---|
| 20 | falta la etiqueta de contenedor o no está en `/proc/self/cgroup` |
| 21 | se detectó actividad externa de inferencia o build |
| 22 | temperatura ≥ 80 °C o no hay zona térmica legible |
| 23 | no se cumple el piso de espacio en disco o inodos |
| 24 | una unidad protegida conocida no está activa |
| 25 | falta `selection.json` o es inválido |

Ninguna puerta mata un proceso, lo espera ni reinicia la ejecución.

---

## Brechas conocidas

- **No se mide tool calling.** `llm_demo` no tiene parámetro de herramientas. El
  servidor `mnncli` de MNN podría exponerlo, pero necesita un build estático
  aparte más cabeceras de OpenSSL, fuera del alcance.
- **Potencia estadística baja.** Una repetición medida por caso de confirmación.
  Alcanza para detectar una diferencia grande, no una del 5 %.
- **El prefill usa IDs de token sintéticos repetidos** en ambos runtimes, al
  estilo de llama-bench. La compresión de tokens está apagada en MNN, así que no
  hay deduplicación activa.
- **MNN reserva `max_all_tokens=8448`** para ambas cargas de 8K, un poco por
  encima del contexto exacto de 8192 de llama.cpp; el RSS se compara con esa
  advertencia declarada.

---

## Criterios de éxito

El A/B vale la pena si, en la carga principal de 8K exacto:

- la decodificación de MNN es al menos 1,3× la de llama.cpp, **o** el RSS pico de
  MNN es al menos 25 % menor con velocidad de decodificación similar; y
- la calidad de MNN en los 9 prompts no es visiblemente peor (sin bucles de
  repetición, sin JSON roto, español conservado); y
- la ejecución se mantiene dentro del presupuesto MemoryMax del orquestador sin
  crecimiento de swap.

Si no, conservar llama.cpp como runtime de servicio y tratar MNN como punto de
referencia.
