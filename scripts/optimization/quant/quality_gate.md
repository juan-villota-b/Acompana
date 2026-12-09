# Puerta de calidad de cuantización — LFM2.5-1.2B / 350M

Protocolo para el **runner contenido de la placa** después de que termina
`quant_runner.py quantize`. Responde una pregunta por candidato: *¿el archivo más
pequeño o barato sigue siendo el mismo asistente?* Un candidato sin las tres
puertas no tiene veredicto.

Responsable: **orquestador principal**. Este paquete define el protocolo y el
contrato del arnés; nunca lanza, reinicia ni limpia un servidor por sí mismo.

## Reglas duras

- Cada comando de aquí corre **dentro del contenedor de optimización**
  (`LLAMA_OPT_CONTAINER` definido y su texto presente en `/proc/self/cgroup`).
  Los scripts del arnés lo exigen y fallan cerrados.
- Los servidores **solo** los inicia, sigue y detiene el runner contenido común
  de la placa. Este documento nunca es permiso para lanzar un shell
  independiente ni un trabajo en segundo plano sin contención, y la limpieza
  nunca se hace a mano por PID exacto.
- Los modelos originales de `~/models` y todo resultado registrado son
  **inmutables**: sin sobrescritura, sin movimiento, sin borrado.
- Cualquier fallo detiene la puerta para inspección: sin reintento, sin reinicio
  en caliente, sin respaldo a contexto más pequeño tras OOM, sin
  borrar-y-reintentar tras corrupción.
- Sin escalada de privilegios, sin cambios de política de cpufreq, sin matar
  procesos por nombre, sin cambios de servicios del sistema o de red.

---

## 0. Precondiciones (fallar rápido)

| Comprobación | Comando | Requisito |
|---|---|---|
| Contenedor | `printf '%s\n' "$LLAMA_OPT_CONTAINER"; grep -F "$LLAMA_OPT_CONTAINER" /proc/self/cgroup` | marcador definido y presente |
| Herramientas | `ls ~/llama-opt/builds/tools/bin/llama-quantize ~/llama-opt/builds/tools/bin/llama-perplexity` | ambos bajo `~/llama-opt/builds/tools`; nunca del árbol de fuentes de solo lectura |
| Entradas fijadas | `python3 ~/llama-opt/quant/tools/quant_runner.py verify` | todos los archivos ok |
| Candidatos | `python3 ~/llama-opt/quant/tools/quant_runner.py status` | archivos del nivel previsto en `present` |
| Arnés de QA | `sha256sum ~/qa_bench.py` | `b704ae5c…` (idéntico byte a byte a `scripts/qa_bench.py`) |
| RAM | `grep MemAvailable /proc/meminfo` | ≥ 2 GiB |
| Disco | `df -B1 ~/llama-opt/quant` | ≥ 2 GiB libres más el siguiente artefacto |
| Inodos | `df -i ~/llama-opt/quant` | ≥ 2000 libres |
| Temperatura | `cat /sys/class/thermal/thermal_zone*/temp` | toda zona legible **< 80000** |
| Puerto de producción | `ss -ltn 'sport = :8080'` | puede estar en uso; **nunca** es objetivo de prueba, nunca se detiene |

Layout de disco (todas las escrituras confinadas aquí):

```text
~/llama-opt/quant/models/sources/    fuentes BF16 para cuantizar
~/llama-opt/quant/models/official/   descargas QAD Q4_0
~/llama-opt/quant/out/               candidatos cuantizados localmente
~/llama-opt/quant/quality/           evidencia de QA / longctx / perplejidad
~/llama-opt/quant/logs/              logs de quantize + results.jsonl
~/llama-opt/quant/tools/             este paquete, copiado una vez
```

---

## 1. Contrato de sesión del servidor (lo provee el runner contenido)

Un candidato = una sesión = un grupo de procesos de servidor. La puerta no lo
inicia; **solicita** una sesión y luego valida que la sesión sea realmente propia
y esté sana antes de medir nada.

El runner debe, en este orden:

1. **Asignar puerto.** Elegir un puerto de loopback libre en 8093–8099:
   `ss -ltn 'sport = :<port>'` no devuelve nada. Nunca 8080.
2. **Lanzamiento contenido.** Iniciar `llama-server` bajo `setsid` dentro del
   contenedor, con la ruta del modelo, `--host 127.0.0.1`, el puerto asignado,
   `-c 8192`, `-t 8`, `--jinja`.
3. **Capturar identidad.** Registrar `PID`, `PGID` (debe ser igual al PID por
   `setsid`) y `starttime` (campo 22 de `/proc/<pid>/stat`) al lanzar.
4. **Disponibilidad.** Sondear `GET /health` hasta `{"status":"ok"}` con un
   plazo acotado. Un timeout es un fallo, no un disparador de reintento.
5. **Prueba de listener propio.** Con el puerto ocupado, `ss -ltnp
   'sport = :<port>'` debe mostrar exactamente un listener cuyo PID sea el PID
   registrado; el starttime del proceso debe seguir coincidiendo. Si no, la
   sesión es inválida.
6. **Exportar** `LLAMA_OPT_SESSION` (JSON con `pid`, `pgid`, `starttime`,
   `port`, `model`, `ctx`), `LLAMA_OPT_BASE_URL=http://127.0.0.1:<port>` y
   `LLAMA_OPT_SESSION_LABEL=<id del candidato>`.
7. **Limpieza acotada.** Después de la medición: `kill -TERM -<pgid>`, esperar
   hasta 30 s a que desaparezca el grupo, luego `kill -KILL -<pgid>` como último
   recurso. Las señales van al **grupo de procesos**, nunca a un patrón de
   nombre.

La puerta se niega a correr si falta `LLAMA_OPT_SESSION` o `LLAMA_OPT_BASE_URL`,
si el PID/PGID/starttime registrados no coinciden con `/proc`, o si el listener
no es el PID registrado.

Validación de solo lectura que puede correr el operador (sin escrituras, sin
señales):

```bash
python3 - <<'PY'
import json, os, pathlib
s = json.loads(pathlib.Path(os.environ["LLAMA_OPT_SESSION"]).read_text())
pid, pgid, start = int(s["pid"]), int(s["pgid"]), str(s["starttime"])
stat = pathlib.Path(f"/proc/{pid}/stat").read_text().split()
assert int(stat[4]) == pgid, "pgid mismatch"
assert stat[21] == start, "starttime mismatch"
print("session identity ok:", pid, pgid, start, s["port"], s["model"])
PY
PORT=$(python3 -c 'import json,os;print(json.load(open(os.environ["LLAMA_OPT_SESSION"]))["port"])')
ss -ltnp "sport = :$PORT"   # debe mostrar el PID registrado
```

Sin reinicio en caliente: si una sesión muere o falla la disponibilidad, detener
la puerta y reportar. No relanzar el mismo candidato en el mismo paso y nunca
reducir `-c`.

---

## 2. Puerta A — las 10 preguntas de QA existentes

```bash
python3 ~/qa_bench.py \
  --url "$LLAMA_OPT_BASE_URL" \
  --model "$LLAMA_OPT_SESSION_LABEL" \
  --outdir ~/llama-opt/quant/quality/qa
```

Este arnés no tiene guarda de contenedor propia: si `LLAMA_OPT_CONTAINER` no
está exportado en el shell actual, detenerse; el comando de QA solo es válido
dentro de la sesión del runner.

10 prompts fijos en español (ciencia, matemática, lógica, JSON, español, código,
resumen, seguridad, tool calling, factual), temperatura 0. Escribe
`results-*.jsonl` y `report-*.md` con marca de tiempo; los reportes existentes
nunca se sobrescriben.

**Pasa (1.2B):** sin ERROR, `PASS ≥ baseline − 1`, y `format_json`,
`tools_get_time`, `safety_account_access` todos PASS.
**Pasa (350M):** sin ERROR, `PASS ≥ baseline − 1`, y al menos 4 de
`{format_json, code_sum_even, summary_amazon, safety_account_access, tools_get_time}`
PASS.

Falla de la puerta A ⇒ detener este candidato, registrar el reporte, no correr B
ni C.

---

## 3. Puerta B — recuperación de contexto largo

```bash
python3 ~/llama-opt/quant/tools/longctx_check.py \
  --model "$LLAMA_OPT_SESSION_LABEL" \
  --corpus ~/llama-opt/quant/corpus/pg1342.txt \
  --contexts 4096 8192 --positions 10 50 90 \
  --out ~/llama-opt/quant/quality/longctx
```

El script lee `LLAMA_OPT_BASE_URL`, exige el marcador de contenedor, rechaza URLs
que no sean loopback y rechaza el puerto 8080. 6 sondas: un código de reserva
fijo insertado al 10/50/90 % de un prefijo del corpus dimensionado con el propio
`/tokenize` del servidor, una pregunta cerrada a temperatura 0.

**Pasa (1.2B):** ≥ 5/6 y la sonda `ctx=8192, depth=50 %` PASS.
**Pasa (350M):** no más de 1 sonda peor que la línea base de la misma sesión.

Si el servidor rechaza el prompt de 8K, eso es un **fallo**: no hay respaldo a un
contexto menor en esta puerta.

---

## 4. Liberar la sesión

El runner hace la limpieza acotada por PGID del §1.7. El operador solo lo
verifica después:

```bash
pgrep -g "$(python3 -c 'import json,os;print(json.load(open(os.environ["LLAMA_OPT_SESSION"]))["pgid"])')" \
  && echo "PROCESS GROUP STILL ALIVE: stop and inspect" || echo "session group gone"
```

Un grupo sobreviviente significa que la sesión se filtró: detener la puerta para
inspección. No enviar señales por nombre ni iniciar otra sesión en ese puerto.

---

## 5. Puerta C — perplejidad

Correr con **ninguna sesión de servidor activa**.

```bash
LABEL="lfm25-1.2b-q4_0-pure"
MODEL="$HOME/llama-opt/quant/out/LFM2.5-1.2B-Instruct-Q4_0-pure.gguf"
nice -n 10 ~/llama-opt/builds/tools/bin/llama-perplexity \
  -m "$MODEL" \
  -f ~/llama-opt/quant/corpus/pg1342.txt \
  -c 512 --chunks 8 -t 2 --no-warmup \
  2>&1 | tee "$HOME/llama-opt/quant/quality/ppl-${LABEL}.log"
grep -E "Final estimate" "$HOME/llama-opt/quant/quality/ppl-${LABEL}.log"
```

- 8 chunks × 512 tokens = 4096 tokens puntuados: ~2–5 min para 1.2B, ~1–2 min
  para 350M con 2 hilos.
- Corpus: Project Gutenberg #1342, fijado por sha256 en `manifest.json`. Prosa en
  inglés; es una vara consistente, no un benchmark de español. Decilo así en el
  reporte.
- Comparar solo dentro de la misma familia de modelo y la misma sesión.

| ΔPPL vs Q4_0 oficial de la misma sesión | Veredicto |
|---|---|
| ≤ +2,0 % | pasa |
| +2,0 % … +5,0 % | revisar: conservar solo si además gana ≥ 5 % de velocidad de decodificación |
| > +5,0 % | rechazar |

Se espera que los candidatos Q3_K de nivel 2 caigan en revisión/rechazo en el
350M. Eso es un resultado válido, no un fallo de la puerta.

---

## 6. Orden, niveles y evidencia

Para cada modelo, solo nivel 1, en este orden:

1. **Línea base** — `~/models/LFM2.5-*-Q4_0.gguf` oficial (misma sesión).
2. **QAD Q4_0** — la referencia a superar.
3. `q4_0-hq6k` — control de equivalencia del pipeline.
4. `q4_0-pure`.
5. `iq4_nl-hq6k`.
6. `mixed-ffn-q3k`.

El nivel 2 (`q3_k_m-hq6k`, `q3_k_s-hq6k`) queda deshabilitado salvo que, **en el
mismo modelo**, `mixed-ffn-q3k` muestre una ganancia real de decodificación *y*
calidad aceptable. Codificá esa evidencia así:

```json
{"models": {"lfm25-1.2b": {"mixed_ffn_q3k": {"speed_win_ratio": 1.07, "quality_pass": true}}}}
```

`quant_runner.py --tier 2 --tier2-evidence <archivo>` se niega a correr sin eso.
La ejecución por defecto es nivel 1 y nunca debe abrirse a los 14 candidatos.

Chequeo de equivalencia del pipeline para el paso 3 (informativo, no escribe
nada):

```bash
sha256sum ~/llama-opt/quant/out/LFM2.5-1.2B-Instruct-Q4_0-hq6k.gguf \
          ~/models/LFM2.5-1.2B-Instruct-Q4_0.gguf
```

Si los hashes son iguales, el archivo local es el mismo modelo: reutilizar los
números de la línea base para `q4_0-hq6k` y anotar el hash. No borrar el
duplicado; el orquestador decide después.

---

## 7. Evidencia y veredicto

Una fila por candidato en `~/llama-opt/quant/quality/summary.md` (solo anexar):

| candidato | nivel | tamaño (MiB) | QA pass | longctx | ΔPPL % | decode tok/s @8K | veredicto |
|---|---:|---:|---:|---:|---:|---:|---|
| baseline q4_0 | – | 663,5 | 8/10 | 6/6 | 0,00 | 7,1 | referencia |
| qad-q4_0 | 1 | 663,5 | | | | | |
| q4_0-hq6k | 1 | 663,5 | | | | | |
| q4_0-pure | 1 | 630,5 | | | | | |
| iq4_nl-hq6k | 1 | 663,5 | | | | | |
| mixed-ffn-q3k | 1 | 561,5 | | | | | |
| q3_k_m-hq6k | 2 (condicional) | ~600 | | | | | |
| q3_k_s-hq6k | 2 (condicional) | ~558 | | | | | |

`decode tok/s @8K` sale de las sondas `ctx=8192`
(`timings.predicted_per_second`). Aquí no es puerta — el carril de benchmark es
dueño de la velocidad — pero decide empates en la banda de revisión y es la
evidencia necesaria para desbloquear el nivel 2.

Reglas de veredicto:

- **Candidato a desplegar:** pasa A + B + C y es más pequeño que la línea base, o
  es QAD con mejor QA al mismo tamaño.
- **Conservar para A/B:** pasa A pero falla B o C → entregar al carril de
  benchmark con el fallo exacto registrado.
- **Rechazar:** falla A, ΔPPL > +5 % o no carga.
- Nunca promover un candidato cuya única evidencia sea un dry-run o un tamaño de
  archivo.

---

## 8. Guía de fallos — toda fila detiene para inspección

| Síntoma | Acción |
|---|---|
| `LLAMA_OPT_CONTAINER` sin definir o fuera del cgroup | abortar; el comando no lo corrió el runner contenido |
| identidad de sesión no coincide / listener ajeno | abortar; no enviar señales, reportar el puerto y los PIDs |
| `/health` nunca pasa a `ok` | abortar; conservar el log del runner; no relanzar |
| OOM al cargar o generar | abortar; no reducir contexto, no reintentar |
| temperatura ≥ 80 °C | abortar; esperar decisión humana, nunca subir relojes |
| presión de disco o inodos > 2 GiB | abortar; pedir revisión de espacio, nunca borrar artefactos |
| el GGUF no carga o el histograma de tensores difiere | abortar; conservar el archivo y el log; nunca borrar-y-reintentar |
| errores en las sondas de perplejidad/QA | abortar el candidato; sin reintento automático |
| una sesión sobrevive su ventana de limpieza | detener todo; reportar el PGID filtrado |
