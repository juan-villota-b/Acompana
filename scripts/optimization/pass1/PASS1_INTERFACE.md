# Interfaz de la pasada 1 — Orange Pi 4A (llama-opt-pass1)

Estado: **arnés reparado tras la revisión de artefactos, todavía nunca
ejecutado.** No ha corrido ningún benchmark, `membench` no se compiló ni ejecutó
en la placa, no se inició ningún servicio y no existe marcador de finalización.
La ejecución sigue bloqueada hasta que el orquestador principal solicite y pase
una segunda revisión de seguridad.

Responsable de validación: orquestador principal.

---

## 1. Archivos

| Ruta | Rol |
|---|---|
| `/home/david/llama-opt/scripts/pass1-run.sh` | punto de entrada, secuencia de bloques |
| `/home/david/llama-opt/scripts/pass1-common.sh` | guardas, contención, puertas, finalización |
| `/home/david/llama-opt/scripts/pass1-validate.py` | validación de forma de cada JSONL |
| `/home/david/llama-opt/scripts/pass1-report.py` | renderiza `results/pass1-summary.md` |
| `/home/david/llama-opt/membench-src/membench.c` | fuente del benchmark de memoria (se compila en ejecución) |
| `/home/david/llama-opt/membench-src/build/membench` | binario, creado solo durante una ejecución real |

No se escribe nada fuera de `~/llama-opt/{scripts,membench-src,results,logs,state}`.
`~/llama.cpp`, `~/models`, sysfs, unidades de systemd y servicios en ejecución
son de solo lectura para este arnés.

## 2. Contrato de arranque

```sh
systemd-run --unit=llama-opt-pass1 --uid=david --gid=david \
  --property=TasksMax=256 --property=MemorySwapMax=0 \
  --property=MemoryMax=2600M --property=MemoryHigh=2200M \
  --property=OOMScoreAdjust=500 --property=KillMode=control-group \
  --property=RuntimeMaxSec=9000 \
  --setenv=LLAMA_OPT_CONTAINER=llama-opt-pass1 \
  --working-directory=/home/david/llama-opt \
  /home/david/llama-opt/scripts/pass1-run.sh
```

`--uid`/`--gid` están soportados por el systemd instalado y son obligatorios para
que la ejecución siga siendo propiedad de `david`. Los gobernadores quedan en
`ondemand`; nada los escribe.

El script se niega (código 2, sin carga, sin COMPLETE.json) salvo que:

- `LLAMA_OPT_CONTAINER` sea exactamente `llama-opt-pass1`;
- `/proc/self/cgroup` contenga `llama-opt-pass1.service`;
- exista `/run/systemd/system`;
- no se esté ejecutando como root;
- `memory.max` del cgroup sea legible, finito y `<= 3072M` (la capa externa de
  contención está probadamente activa).

Después toma un `flock` no bloqueante en
`/home/david/llama-opt/state/runner.lock`; un segundo runner sale con 2 y nombra
al dueño actual desde `runner.lock.owner`.

### Prechequeo de solo lectura

```sh
/home/david/llama-opt/scripts/pass1-run.sh --check
```

`--check` corre el preflight de solo lectura (zonas térmicas, salud, memoria,
disco, procesos ajenos, puntos planificados), no inicia nada, no escribe
COMPLETE.json y solo omite la guarda de identidad.

## 3. Contrato de parada

| Acción | Efecto |
|---|---|
| `touch /home/david/llama-opt/state/pass1.stop` | se comprueba antes de cada punto y cada 1–5 s dentro de un comando en ejecución. Solo el PGID propio recibe SIGTERM; la ejecución termina `aborted` (salida 4). El arnés nunca borra el archivo. |
| `systemctl stop llama-opt-pass1` | SIGTERM al cgroup; el trap termina solo su PGID verificado, finaliza, escribe COMPLETE.json y sale con 4. |
| `systemctl kill -s KILL llama-opt-pass1` | sin limpieza en espacio de usuario; el cgroup externo es la capa de contención. Los datos crudos quedan, no se escribe marcador. |
| Vencimiento de `RuntimeMaxSec` | igual que `systemctl stop`. |

Un archivo de parada nunca provoca reintento, reinicio ni señal a algo que el
script no posea.

## 4. Modelo de contención

Cada comando pesado se lanza como `setsid --wait --fork`, así que la carga se
convierte en líder de sesión (`PGID == PID`). Antes de cualquier señal el arnés
vuelve a leer `/proc/<pid>/stat` y exige que `pid`, `starttime`,
`pgrp == pgid == pid` y `comm == basename(argv[0])` coincidan con la identidad
registrada.

Solo entonces envía `TERM` (o `KILL` tras 20 s de gracia) a `-PGID`. Comando,
PID, PGID, starttime, estado de salida, bandera de OOM y temperatura pico van a
`results/pass1/<run_id>/commands.tsv`.

**Hijo no verificable.** Si un hijo existe pero su identidad no se puede
verificar (falta el pidfile o el starttime no coincide), el arnés nunca le envía
señales ni espera sin límite: sondea a su lanzador por un tiempo acotado (30–60
s), luego registra `harness_error`, detiene la ejecución y deja el proceso al
cgroup externo de systemd (`KillMode=control-group` + `RuntimeMaxSec=9000`), que
es el respaldo documentado. La lógica del script no puede colgarse
indefinidamente en un hijo.

El cgroup es la segunda capa de contención, independiente. Nada usa `pkill`,
`killall`, mutación de `systemctl`, `reboot`, `drop_caches`, `swapoff` ni cambios
de red; los gobernadores solo se leen.

## 5. Secuencia (solo pasada 1)

1. **Build y humo de membench**: `/usr/bin/gcc -O3 -pthread -std=c11 -Wall
   -Wextra -o build/membench membench.c -lm` (sin ccache), luego un humo de 16
   MiB a un hilo que debe validar antes de empezar el barrido.
2. **Barrido de membench**: `read` y `triad`, 256 MiB y 768 MiB, hilos 1–8, 5
   repeticiones, cada repetición con al menos 400 ms de tráfico. `--size-mib` es
   la huella total; triad usa tres arreglos de N/3.
3. **Línea base, LFM2.5-1.2B-Instruct-Q4_0**, luego **LFM2.5-350M-Q4_0**. Por
   modelo, fijo `-t 6 -ctk f16 -ctv f16 --repack 1 -lm auto -fa auto -r 5 -o
   jsonl -oe jsonl`:

   | punto | comando | filas JSONL | n_ctx |
   |---|---|---|---|
   | d0 | `-p 0 -n 512 -d 0` | 1 fila `n_prompt=0, n_gen=512, n_depth=0` | 512 |
   | 4k | `-p 0 -n 512 -d 3584` | 1 fila `0 / 512 / 3584` | 4096 |
   | 8k | `-p 0 -n 512 -d 7680` | 1 fila `0 / 512 / 7680` | 8192 |
   | pp512 | `-p 512 -n 0 -d 0` | 1 fila `512 / 0 / 0` | 512 |

   Los puntos de profundidad son solo generación: llama-bench hace prefill de
   `n_depth` tokens una vez al inicio del bucle de repeticiones y luego restaura
   el estado cacheado de la secuencia para cada repetición posterior, así que las
   repeticiones no vuelven a pagar el prefill. El punto pp512 es una invocación
   aparte y no se mezcla con los puntos de profundidad.

   `n_ctx` **no** es un campo del JSONL de llama-bench. Cada fila lleva
   `n_prompt`, `n_gen`, `n_depth`; el arnés calcula
   `n_ctx = n_prompt + n_gen + n_depth` y el validador exige el triple exacto por
   punto.
4. **Opcional** barrido de hilos/afinidad (intencionalmente corto): `-p 128 -n
   128 -d 0 -r 3` con `(4,0xf0,s1) (5,0xf8,s1) (6,0xfc,s1) (7,0xfe,s1)
   (8,0xff,s1) (6,auto,s0) (6,0xfc,s0)`, ambos modelos. Filas esperadas:
   `128:0:0` y `0:128:0`.
5. **Opcional** sanidad de repack: `--repack 0|1`, `-p 512 -n 128 -d 0 -r 3`,
   ambos modelos. Filas esperadas: `512:0:0` y `0:128:0`.
6. Resumen renderizado solo desde resultados validados.

Los bloques opcionales arrancan solo si el presupuesto restante cubre su
estimación (900 s de barrido, 600 s de repack). Presupuesto por defecto 7200 s;
`--max-runtime SEC` o `PASS1_MAX_RUNTIME_SEC` lo anulan. El tiempo de pared
esperado es de unos 60–75 min.

## 6. Puertas antes de cada comando pesado

- `cpul_thermal_zone` y `cpub_thermal_zone` legibles; si no, abortar.
- `< 80 °C` para arrancar; `>= 80 °C` aborta sin reinicio en caliente; 65–80 °C
  enfría hasta `< 65 °C` (máx. 600 s) o aborta.
- Muestreo dentro del bloque cada 1–5 s; `>= 85 °C` envía SIGTERM solo al PGID
  propio.
- `MemAvailable >= 1024 MiB`; margen de cgroup `>= 800 MiB` bajo `memory.max`.
- `>= 5 GiB` libres y `>= 50.000` inodos libres en el sistema de archivos de
  `~/llama-opt`.
- Ningún `llama-bench`, `llama-cli`, `llama-server`, `llama-quantize`, MNN,
  cmake, ninja ni compilador gcc/clang fuera de la sesión de esta ejecución;
  esperar hasta 120 s y luego abortar. Nunca se mata.
- `protected_health.sh` informa `orangepi-status`, `ssh`, `tailscaled`,
  `NetworkManager` y `caddy` todos `active`.

## 7. Resultados y formatos exactos

```text
~/llama-opt/results/pass1-summary.md          resumen renderizado (solo datos validados)
~/llama-opt/results/pass1/COMPLETE.json       se escribe una vez, solo en una ejecución real
~/llama-opt/results/pass1/heartbeat.json      se sobrescribe por bloque/punto
~/llama-opt/results/pass1/<run_id>/plan.tsv        60 puntos planificados
~/llama-opt/results/pass1/<run_id>/manifest.tsv    estado por punto
~/llama-opt/results/pass1/<run_id>/commands.tsv    comando + identidad + resultado
~/llama-opt/results/pass1/<run_id>/resources.tsv   temps, mem, swap, freqs
~/llama-opt/results/pass1/<run_id>/inventory.{before,after}.tsv
~/llama-opt/results/pass1/<run_id>/raw/llama-bench/*.jsonl (+ .stderr.jsonl)
~/llama-opt/results/pass1/<run_id>/raw/membench/*.jsonl
~/llama-opt/logs/pass1/<run_id>/run.log
~/llama-opt/logs/pass1/<run_id>/health.log
~/llama-opt/logs/pass1/<run_id>/blocks/*.log
~/llama-opt/state/pass1.stop
~/llama-opt/state/runner.lock(.owner)
```

Cabecera de `commands.tsv` (TSV, una fila por invocación):

```text
ts  point  rc  pid  pgid  starttime  emergency  oom  temp_max_mc  cmd
```

`cmd` es el comando completo citado con `printf '%q'`; cualquier tab o salto de
línea literal se reemplaza por un espacio para que la fila siga siendo
parseable. Columnas de `manifest.tsv`:
`block, point, status, rc, started, ended, artifact, reason`.

### Convención del validador

```sh
pass1-validate.py llamabench <file> <n_prompt>:<n_gen>:<n_depth>[,<shape>...]
pass1-validate.py membench  <file> <expected_repetitions>
```

Deben aparecer exactamente las formas listadas (multiconjunto), cada fila debe
llevar el mismo triple con el que se pidió, toda línea no vacía debe ser JSON
válido (las líneas malformadas fallan, nunca se omiten), las muestras deben ser
positivas y el `n_ctx` derivado se imprime para el registro.

### Detección de finalización

Sondear `~/llama-opt/results/pass1/COMPLETE.json`; se escribe de forma atómica
(`tmp` + `mv`) solo en la ruta EXIT de una ejecución que pasó la guarda.

```json
{"run_id":"20261207T000000Z-1234","status":"complete","exit_code":0,
 "reason":"none","started":"...","ended":"...",
 "mandatory_total":42,"mandatory_ok":42,"optional_skipped":0,
 "provenance":"ok","summary":".../pass1-summary.md",
 "manifest":".../manifest.tsv","raw_dir":".../raw",
 "exit_conditions":{"oom":"no","thermal":"no","stop_file":"no"}}
```

`heartbeat.json` (`phase`, `point`, `updated_epoch`) distingue “corriendo” de
“estancado”; sin actualización por 15 min significa revisar
`journalctl -u llama-opt-pass1`.

### Códigos de salida

| código | estado | significado |
|---|---|---|
| 0 | `complete` | todos los puntos obligatorios validados; los opcionales corrieron o se omitieron antes de ejecutar por presupuesto |
| 2 | — | rechazo de guarda, sin carga, sin COMPLETE.json |
| 3 | `partial` | falta al menos un punto obligatorio (presupuesto) o se omitió un bloque opcional por presupuesto |
| 4 | `aborted` | térmica, memoria/margen de cgroup, disco, salud, carga ajena, archivo de parada o SIGTERM |
| 5 | `failed` | fallo de build, salida distinta de cero, JSONL inválido/ambiguo, entradas faltantes, procedencia cambiada, hijo no verificable |
| 6 | `oom` | `oom_kill` del cgroup aumentó, o la carga murió con SIGKILL |

## 8. Comportamiento ante fallos

- Cualquier punto cuyo estado no sea `ok` — obligatorio **u opcional** — detiene
  todo el trabajo posterior de inmediato. No hay reintento ni continuación
  parcial; el resumen lista cada punto restante como no iniciado.
- Las omisiones por presupuesto ocurren **antes** de que arranque un comando y
  son el único hueco no fatal.
- Temperatura ilegible → abortar; `>= 80 °C` → abortar; `>= 85 °C` a mitad de
  bloque → TERM al PGID propio y KILL tras 20 s.
- MemAvailable / margen de cgroup / disco / inodos bajo el piso → abortar.
- Proceso pesado ajeno → esperar 120 s y luego abortar; nunca se mata.
- JSONL inválido o truncado, o forma incorrecta → `ambiguous`, ejecución
  `failed`.
- OOM → ejecución `oom`, sin reintento.
- Cambio de procedencia (git HEAD/estado sucio, SHA256 de binario o modelo) →
  `failed`.

## 9. Lo que el arnés deliberadamente no hace

- no usa `pkill`, `killall`, `systemctl`, `reboot`, `drop_caches`, `swapoff`;
- no escribe gobernadores ni sysfs, no cambia la red;
- no compila `~/llama.cpp`, no modifica modelos, no usa ccache;
- no reintenta, no reinicia automáticamente, no hace reruns de mejor esfuerzo;
- no borra resultados ni logs previos.

## 10. Puntos abiertos para la segunda revisión de seguridad

1. `membench.c` solo se comprobó con `gcc -fsyntax-only`; nunca se compiló a
   binario ni se ejecutó. La primera ejecución real lo compila con `gcc -O3 … -lm`
   y condiciona el barrido al punto de humo de 16 MiB.
2. Los ayudantes de contención se probaron localmente con `sleep` (salida
   normal, salida distinta de cero, archivo de parada, temperatura ilegible,
   identidad no verificada), no con llama-bench.
3. La estimación de runtime (60–75 min) es analítica.
4. La guarda exige `memory.max <= 3072M`; revisar si cambian las propiedades del
   servicio.
5. La suposición de línea base se verificó en el código en `56354d9`:
   `n_prompt == 0` omite la instancia de prompt, y el estado de profundidad se
   cachea entre repeticiones mediante `llama_state_seq_{get,set}_data`. Volver a
   verificar si llama.cpp cambia.
