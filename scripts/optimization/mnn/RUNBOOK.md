# RUNBOOK — ejecución desatendida y contenida

Contrato de ejecución del A/B de MNN. Corré las fases en orden, cada una dentro
de un servicio transitorio contenido con MemoryMax. No ejecutes los tres scripts
pesados directamente por SSH: se niegan con salida 20 salvo que
`LLAMA_OPT_CONTAINER` coincida con `/proc/self/cgroup`.

- Host: `usuario@host-tailscale` (Tailscale)
- Espacio de trabajo: `~/llama-opt/mnn` (nunca `~/llama.cpp`)
- Responsable de validación: orquestador principal
- Gobernador: **solo registro**. La placa conserva su gobernador `ondemand`
  actual; ningún script o paso lo cambia, restaura ni reintenta.
- Sudo: no se usa en ningún lugar.
- Reintentos: ninguno. Un fallo se inspecciona, no se reinicia.

Duración total esperada: **2–4 h**, dominada por el build `-j1`.

---

## 0. Comprobaciones estáticas locales (repetir si cambian los archivos)

```bash
cd ~/Documentos/Semestre_VIII/orange-pi/scripts/optimization/mnn
bash -n lib_preflight.sh build_mnn.sh download_model.sh run_bench_mnn.sh run_baseline_llamacpp.sh
python3 -m py_compile run_with_rss.py compare_results.py select_threads.py gen_quality_prompts.py
python3 -m json.tool manifest.json >/dev/null
python3 gen_quality_prompts.py --check
```

Esperado: todo sale con 0 y `prompts are up to date`.

---

## 1. Copiar el kit

```bash
ssh usuario@host-tailscale 'mkdir -p ~/llama-opt/mnn'
scp -r scripts/optimization/mnn/. usuario@host-tailscale:~/llama-opt/mnn/
ssh usuario@host-tailscale 'chmod +x ~/llama-opt/mnn/*.sh ~/llama-opt/mnn/*.py'
```

Si el home del usuario de la placa no es `/home/david`, reescribí las rutas
absolutas:

```bash
ssh usuario@host-tailscale 'cd ~/llama-opt/mnn && sed -i "s#$HOME/llama-opt/mnn#$HOME/llama-opt/mnn#g" configs/*.json && grep -h base_dir configs/*.json'
```

Esperado: `scp` y `chmod` salen con 0; tres líneas `base_dir` apuntan al
espacio de trabajo real.

---

## 2. Registrar el entorno (sin cambios)

```bash
ssh usuario@host-tailscale 'cd ~/llama-opt/mnn && mkdir -p logs && {
  date -u; uname -a; nproc; free -m; df -h ~; df -i ~
  cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
  for z in /sys/class/thermal/thermal_zone*; do echo "$z $(cat $z/temp 2>/dev/null)"; done
  systemctl is-active ssh tailscaled NetworkManager caddy 2>/dev/null
  pgrep -af "llama-server|llama-cli|cmake --build|cc1plus" || true
} | tee logs/env-before.txt'
```

La línea del gobernador solo se registra. No la cambies. Ambos runtimes heredan
el mismo gobernador, que es lo que hace justa la comparación.

**Abortar y reprogramar si:** un servicio protegido está caído, ya hay un
`llama-server` o un build corriendo, una zona térmica está en 80 °C o más, o el
espacio libre baja de 6 GiB.

---

## 3. Compilar MNN (`-j1`, 60–150 min)

```bash
TAG=llama-opt-mnn-build
systemd-run --wait --pipe --unit=$TAG \
  --uid=david --gid=david \
  --property=MemoryMax=2600M \
  --setenv=LLAMA_OPT_CONTAINER=$TAG \
  --working-directory=$HOME/llama-opt/mnn \
  $HOME/llama-opt/mnn/build_mnn.sh
```

El script también escribe en `~/llama-opt/mnn/logs/`. Revisá el resultado:

```bash
journalctl -u llama-opt-mnn-build --no-pager | tail -40
cat ~/llama-opt/mnn/build-info.txt
sha256sum ~/llama-opt/mnn/build/llm_demo ~/llama-opt/mnn/build/llm_bench
```

| Salida | Significado | Acción |
|---:|---|---|
| 0 | compilado y verificado | continuar |
| 2 | preflight o política de JOBS | inspeccionar; corregir la causa; no reintentar a ciegas |
| 3 | el pin del código no coincide | inspeccionar `git -C src/MNN log -1`; detenerse |
| 4 | falló schema/flatc | inspeccionar el log |
| 5 | falló la configuración | inspeccionar el log |
| 6 | falló el build (posible OOM) | inspeccionar; si fue OOM, liberar memoria y repetir `-j1`. `-j2` no es una ruta de recuperación |
| 7 | falló la verificación del binario | revisar `ldd build/llm_demo` |
| 20 | guarda de contenedor | lanzar por `systemd-run` con la etiqueta correcta |
| 21 | actividad externa | reprogramar; nunca matar |
| 22 | aborto térmico | enfriar; reprogramar |
| 23 | aborto por disco/inodos | liberar espacio; reprogramar |
| 24 | servicio protegido caído | arreglar el servicio; reprogramar |

**No hay reintento automático** ni degradación automática a `-j2`. `JOBS=2` es
una anulación deliberada del orquestador para un rebuild *posterior* y se
rechaza salvo que exista `build/.jobs1-ok` de un build `-j1` exitoso. Un `-j1`
fallido se corrige y se repite en `-j1`, nunca se promueve a `-j2` como
recuperación.

---

## 4. Descargar y verificar el modelo (3–10 min)

Este paso depende de red y disco, no de CPU; no necesita la guarda de contenedor
pero igual debe manejarlo el orquestador.

```bash
ssh usuario@host-tailscale 'cd ~/llama-opt/mnn && ./download_model.sh'
```

Esperado: salida 0, seis archivos, `total_bytes=663732450` y
`models/LFM2.5-1.2B-Instruct-MNN/DOWNLOAD-INFO.txt` con SHA-256 coincidente.

| Salida | Significado |
|---:|---|
| 0 | los seis archivos verificados |
| 2 | falta disco o curl |
| 3 | fallo de red tras los reintentos (reanudar con el mismo comando) |
| 4 | checksum no coincide tras un reintento limpio; no usar el modelo |

---

## 5. Barrido de 4/6/8 hilos (ambos runtimes, 6–12 min)

Elegí un id de campaña y pasalo a todas las fases:

```bash
RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)
echo "$RUN_ID"
```

Barrido de MNN:

```bash
TAG=llama-opt-mnn-screen
systemd-run --wait --pipe --unit=$TAG \
  --uid=david --gid=david \
  --property=MemoryMax=1400M \
  --setenv=LLAMA_OPT_CONTAINER=$TAG \
  --setenv=PHASE=screen \
  --setenv=RUN_ID=$RUN_ID \
  --working-directory=$HOME/llama-opt/mnn \
  $HOME/llama-opt/mnn/run_bench_mnn.sh
```

Barrido de llama.cpp:

```bash
TAG=llama-opt-llama-screen
systemd-run --wait --pipe --unit=$TAG \
  --uid=david --gid=david \
  --property=MemoryMax=1400M \
  --setenv=LLAMA_OPT_CONTAINER=$TAG \
  --setenv=PHASE=screen \
  --setenv=RUN_ID=$RUN_ID \
  --working-directory=$HOME/llama-opt/mnn \
  $HOME/llama-opt/mnn/run_baseline_llamacpp.sh
```

Si los GGUF no están bajo `$HOME` a profundidad 4, definilos explícitamente con
`--setenv=GGUF_QAD=/ruta/absoluta` y, opcionalmente,
`GGUF_Q4_0=/ruta/absoluta`.

Seleccioná los hilos de confirmación:

```bash
ssh usuario@host-tailscale "cd ~/llama-opt/mnn && python3 select_threads.py --run-dir results/$RUN_ID"
```

Esperado: `selection.json` en `results/$RUN_ID/selection.json`, con un hilo
seleccionado por runtime/modelo y la tabla completa del barrido.

| Salida | Significado |
|---:|---|
| 0 | selección escrita |
| 2 | no hay datos de barrido |
| 3 | grupo 4/6/8 incompleto (un caso se omitió o falló) |

No elijas un número de hilos a mano. Si un grupo está incompleto, corregí la
causa y repetí esa fase de barrido; la fase de confirmación se niega a arrancar
sin una selección válida.

---

## 6. Confirmar con el hilo seleccionado (40–70 min)

Confirmación de MNN (8K exacto principal + comparación n_ctx=8320 + arranque en
frío + calidad):

```bash
TAG=llama-opt-mnn-confirm
systemd-run --wait --pipe --unit=$TAG \
  --uid=david --gid=david \
  --property=MemoryMax=2000M \
  --setenv=LLAMA_OPT_CONTAINER=$TAG \
  --setenv=PHASE=confirm \
  --setenv=RUN_ID=$RUN_ID \
  --working-directory=$HOME/llama-opt/mnn \
  $HOME/llama-opt/mnn/run_bench_mnn.sh
```

Confirmación de llama.cpp:

```bash
TAG=llama-opt-llama-confirm
systemd-run --wait --pipe --unit=$TAG \
  --uid=david --gid=david \
  --property=MemoryMax=2000M \
  --setenv=LLAMA_OPT_CONTAINER=$TAG \
  --setenv=PHASE=confirm \
  --setenv=RUN_ID=$RUN_ID \
  --working-directory=$HOME/llama-opt/mnn \
  $HOME/llama-opt/mnn/run_baseline_llamacpp.sh
```

Si falla el descubrimiento de GGUF, agregá
`--setenv=GGUF_QAD=/ruta/real/archivo.gguf` y, cuando exista,
`--setenv=GGUF_Q4_0=/ruta/real/archivo.gguf` al mismo comando. No los apuntes a
marcadores de posición.

Qué corre:

| Directorio | Carga | n_ctx | Rol |
|---|---|---:|---|
| `mnn/primary`, `llamacpp/primary` | pp7680 + tg512 | 8192 | **8K exacto principal** |
| `mnn/comparison`, `llamacpp/comparison` | pp8192 + tg128 | 8320 | secundaria, no principal |
| `mnn/quality` | 9 prompts, tope 300 tokens | ~1K | lectura manual de calidad |

`llama-bench` siempre corre con `-fa on`. Si el binario instalado no anuncia
`<on|off|auto>`, el script sale con 2 y se niega a adivinar un alias numérico.

| Salida | Significado |
|---:|---|
| 0 | fase completada |
| 2 | falló preflight/sintaxis |
| 3 | falta binario/modelo/config/prompt |
| 4 | falló un hijo |
| 5 | la puerta de recursos rechazó un caso |
| 20–25 | preflight que falla cerrado (contenedor, actividad, térmica, disco, servicio, selección) |

Si la puerta de 8K rechaza un caso, no bajes la puerta a mano. Reportalo al
orquestador; la comparación secundaria n_ctx=8320 no sustituye a la principal.

---

## 7. Comparar y exportar

```bash
ssh usuario@host-tailscale "cd ~/llama-opt/mnn && python3 compare_results.py --run-dir results/$RUN_ID --out results/$RUN_ID/comparison.md && cat results/$RUN_ID/comparison.md"
```

El reporte tiene cuatro secciones: barrido de hilos, hilos seleccionados, 8K
exacto principal y comparación secundaria n_ctx=8320. Citá solo la sección
principal como resultado de 8K.

Copiá la campaña de vuelta al portátil:

```bash
mkdir -p scripts/optimization/mnn/results
scp -r usuario@host-tailscale:~/llama-opt/mnn/results/<RUN_ID> \
       scripts/optimization/mnn/results/
scp usuario@host-tailscale:~/llama-opt/mnn/logs/*.log \
       scripts/optimization/mnn/results/<RUN_ID>/ 2>/dev/null || true
```

---

## 8. Fin de la ejecución — sin limpieza dentro del run

La ejecución desatendida deja `work/` y `work/tmp` en su lugar. **No hay
comandos de borrado en este runbook** ni paso de limpieza en ningún script.

Si más adelante hace falta limpiar caché, es una acción manual separada, fuera
de la ejecución desatendida, después de verificar la ruta exacta. No borres
`src/`, `build/`, `models/` ni `results/` de la campaña.

Estado final a registrar:

```bash
ssh usuario@host-tailscale '{
  date -u
  free -m
  df -h ~; df -i ~
  cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
  for z in /sys/class/thermal/thermal_zone*; do echo "$z $(cat $z/temp 2>/dev/null)"; done
  pgrep -af "llama-server|llama-cli|cmake --build|cc1plus" || true
} | tee ~/llama-opt/mnn/logs/env-after.txt'
```

La línea del gobernador debe coincidir con la registrada en el paso 2, porque
nada en este runbook la cambia.

---

## 9. Lista final de evidencia

- [ ] `logs/build-console.log` / journal + `build-info.txt` (commit, `-j1`, hashes)
- [ ] `logs/download-console.log` + `DOWNLOAD-INFO.txt` (seis hashes)
- [ ] `logs/env-before.txt` + `logs/env-after.txt` (mismo gobernador, temperaturas)
- [ ] `results/<RUN_ID>/selection.json` + tablas de barrido de ambos runtimes
- [ ] `results/<RUN_ID>/mnn/primary/*`, `llamacpp/primary/*`
- [ ] `results/<RUN_ID>/mnn/comparison/*`, `llamacpp/comparison/*`
- [ ] `results/<RUN_ID>/mnn/quality/*.stdout.txt` (9 archivos) + veredicto manual
- [ ] `results/<RUN_ID>/comparison.md`
- [ ] Estado de salida de cada `systemd-run` y script de arriba
- [ ] Etiqueta de contenedor usada en cada fase

---

## 10. Condiciones de aborto / parada

Detenerse y reportar; no improvisar, no reiniciar en caliente:

1. Cualquier servicio protegido (`ssh`, `tailscaled`, `NetworkManager`, `caddy`,
   `orangepi-status`) no está activo.
2. La temperatura llega a 80 °C, o una zona térmica se vuelve ilegible.
3. El swap crece más de 64 MiB durante una ejecución.
4. Dos ejecuciones de confirmación idénticas difieren más de 25 %.
5. El commit fijado o cualquier hash de modelo no coincide.
6. `MemAvailable` baja de 400 MiB.
7. La etiqueta de contenedor no aparece en el cgroup del proceso.
8. Hay un `llama-server`, `llama-cli`, `llm_bench`, `llm_demo`, `llama-bench`,
   `cmake --build`, `cc1plus` o `ninja` externo corriendo.

La recuperación es siempre: detener la unidad transitoria
(`systemctl stop <tag>.service`), conservar los logs, reportar. Nunca matar por
nombre de proceso.
