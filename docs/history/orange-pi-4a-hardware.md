# Hardware — Orange Pi 4A (histórico)

> Inventario histórico de la placa usada en la optimización. No es el hardware
> objetivo del producto; ver [`../embedded.md`](../embedded.md).

Inventario completo tomado por SSH el **2026-12-06**, en modo solo lectura.
Todos los datos son observados en la placa, salvo donde se marca "según especificación".

---

## 1. Identificación

| Campo | Valor |
|---|---|
| Hostname | `orange-server` |
| Placa | **Orange Pi 4A** (`BOARD=orangepi4a`, `BOARD_NAME="OPI 4A"`) |
| Familia | `sun55iw3` |
| SoC | Allwinner **A523** (`compatible = allwinner,a523`, `sun55iw3p1`) |
| Device tree model | `sun55iw3` |
| Imagen | `orangepi-build` 1.0.4, `user-built`, branch `current` |
| OS | Debian **12.15** (bookworm), arm64 |
| Kernel | **5.15.147-sun55iw3** (vendor, no mainline) |

> Nota: el SoC se anuncia como A523; la familia de kernel es `sun55iw3`, la misma
> que usan las T527. Es la línea octa-core Cortex-A55 de Allwinner.

---

## 2. CPU

| Campo | Valor |
|---|---|
| Arquitectura | `aarch64` |
| Modelo | 8 × **Cortex-A55** |
| Topología | 2 clústeres × 4 núcleos, 1 hilo por núcleo |
| Frecuencias disponibles | 408, 672, 792, 936, 1008, 1104, 1224, 1320, **1416 MHz** |
| Frecuencia actual (idle) | 1416 MHz en cpu0 |
| `lscpu` máx. declarado | 1800 MHz (no aparece en la tabla de cpufreq) |
| Gobernador | `ondemand` |
| Gobernadores disponibles | conservative, ondemand, userspace, powersave, performance, schedutil |
| Extensiones | fp, asimd, aes, pmull, sha1, sha2, crc32, atomics, fp16, dotprod |

**Lectura de ingeniería:** 8 núcleos A55 sin SMT. Para LLM en CPU esto es un
`llama.cpp` con 8 hilos; el cuello de botella será el ancho de banda de memoria,
no la frecuencia. El gobernador `ondemand` puede meter ruido en las mediciones:
para benchmark conviene fijar `performance`.

---

## 3. Memoria

| Campo | Valor |
|---|---|
| Total | **3,940,856 kB ≈ 3.76 GiB** (módulo comercial de 4 GB) |
| Disponible con contenedores | 1,430,008 kB ≈ 1.36 GiB |
| **Disponible ahora** | **≈ 2.2 GiB** (tras detener `tam-*`) |
| Shared | 139 MiB (antes) / 1.5 MiB (ahora) |
| Cached | 1.34 GiB |
| Swap | **zram0 de 1.9 GB**, 11 MiB usados |
| zram1 | 50 MB, montado en `/var/log` |

**Por qué importa:** con 2.2 GiB libres cabe un modelo Q4 de ~0.7–1.0 GB más KV
cache y overhead, pero el margen sigue siendo corto. El sistema hace swap sobre
zram (comprimido en la propia RAM), lo que degrada la latencia de forma no lineal
si se pasa de la raya.

### Consumo después de detener los contenedores (top por RSS)

| Proceso | RSS |
|---|---|
| `dockerd` | ~672 MB |
| `orangepi-status` | ~634 MB |
| `containerd` | ~63 MB |
| `tailscaled` | ~47 MB |
| `caddy` | ~24 MB |

Antes de detenerlos, `gunicorn` (~695 MB) y `postgres` (~143 MB) ocupaban otros
~840 MB. Ya no están corriendo.

---

## 4. Almacenamiento

| Campo | Valor |
|---|---|
| Dispositivo raíz | `/dev/mmcblk1p1` |
| Tipo | **microSD de 32 GB** (`SD32G`, `mmcblk1`, manfid `0x9f`) |
| Tamaño | 29.1 GB |
| Uso | 12 GB usados, **17 GB libres (41%)** |
| Rotacional | No |
| eMMC / NVMe | **No hay** |
| mtdblock0 | 16 MB (SPI flash de arranque) |

**Riesgo:** todo el sistema, Docker y los modelos viven en la SD. La lectura
secuencial sirve para cargar pesos, pero el arranque en frío y el I/O aleatorio
son lentos. También hay desgaste: evitar benchmarks que escriban logs masivos.

---

## 5. GPU y NPU

### GPU

| Campo | Valor |
|---|---|
| Device tree | `gpu@1800000`, `compatible = arm,mali-valhall` |
| Modelo esperado | Mali-G57 MC1 (según especificación del A523) |
| Nodos | `/dev/dri/card1`, `/dev/dri/renderD128` |
| Driver del display | `sunxi-drm` (card0) |

Hay **render node**, pero no se detectó stack de cómputo (OpenCL, Vulkan compute,
Mesa panfrost/panthor). Ollama y llama.cpp no la usan. GPU descartada para LLM.

### NPU

| Campo | Valor |
|---|---|
| Device tree | `npu@7122000`, `compatible = allwinner,npu` |
| Zona térmica | `npu_thermal_zone` (45.6 °C en idle) |
| Módulos del kernel | `galcore.ko` y `vipcore.ko` en `bsp/drivers/npu/` |
| Módulos cargados | **Ninguno** (`lsmod` sin npu/galcore/vipcore) |
| `/dev/npu*` | **No existe** |
| Runtime de usuario | **No instalado** |

**Conclusión:** la NPU está en el silicio y en el device tree, pero **no es
usable** en el estado actual. Habilitarla requeriría cargar el driver vendor,
conseguir el runtime AW-NNA y compilar/conseguir modelos convertidos. Es un
proyecto aparte, no un atajo para este benchmark.

---

## 6. Red

| Interfaz | Estado | Dirección | Notas |
|---|---|---|---|
| `eth0` | UP | `<IP-LAN>/24` | **100 Mbps full duplex** |
| `wlan0` | DORMANT | — | MAC `<MAC-WLAN>` |
| `tailscale0` | UP | **`<IP-TAILSCALE>/32`** | malla Tailscale |
| Docker bridges | UP/DOWN | `172.17–172.20.0.1/16` | redes de contenedores |

- La placa está en una subred LAN privada; el portátil de trabajo estaba en
  otra subred. **La IP LAN no era alcanzable directamente.**
- El acceso estable era Tailscale.
- `eth0` a 100 Mbps limita las descargas a ~11 MB/s teóricos. Un GGUF de 1 GB
  tarda ~1.5 min como mínimo; en la práctica, más.
- No hay `lspci` con dispositivos útiles: solo un puente PCIe/USB3 Synopsys.
  Sin ranura NVMe.

---

## 7. Térmica y energía

| Zona | Temperatura idle |
|---|---|
| `cpul_thermal_zone` | 47.6 °C |
| `cpub_thermal_zone` | 47.1 °C |
| `gpu_thermal_zone` | 45.6 °C |
| `npu_thermal_zone` | 45.6 °C |
| `ddr_thermal_zone` | 47.2 °C |
| `axp2202-usb` | 35.2 °C |

No se midió consumo eléctrico ni temperatura bajo carga sostenida. Para un
benchmark de varios minutos hay que registrar la temperatura al final de cada
corrida: si entra en throttling, los tokens/s dejan de ser comparables.

---

## 8. Software instalado

| Herramienta | Versión |
|---|---|
| Python | 3.11.2 |
| GCC | 12.2.0 (Debian) |
| Git | 2.39.5 |
| Docker | **29.10.0** |
| Docker Compose | v5.8.0 |
| `cmake` | **No detectado en PATH** |
| `pip3` | **No detectado en PATH** |
| Ollama | **No instalado** |

### Contenedores

| Nombre | Imagen | Estado | Límite | Uso |
|---|---|---|---|---|
| `tam-labs` | `tam-labs:1.8.0` | **Exited (0)** | 256 MiB | 11.7 MiB |
| `tam-rag` | `tam-rag:1.5.0` | **Exited (0)** | 768 MiB | 708 MiB |
| `tam-db` | `pgvector/pgvector:pg17` | **Exited (0)** | 512 MiB | 197 MiB |
| `billetes-lab` | `billetes-lab:1.2.0` | Exited (0), 5 días | — | — |

Los tres `tam-*` se detuvieron a pedido del usuario el **2026-12-06** para
liberar RAM. No se borraron: se reactivan con `docker start`. Pertenecen al
proyecto Compose `tam-labs`, con directorio de trabajo `/srv/apps/tam-labs`.

Docker ocupa 2.57 GB en imágenes y 3.59 GB en build cache (1.8 GB reclamable).

---

## 9. Acceso

> Los datos concretos de red, usuario y llaves se omiten de esta copia pública.

| Campo | Valor |
|---|---|
| Usuario | cuenta local de la placa |
| Grupos | `sudo`, `video`, `docker` |
| Llave | ED25519 configurada en el equipo de trabajo |
| Host key | registrada en `known_hosts` |
| Hostname | `orange-server` |
| Uptime al medir | 6 días, 5 h |

### Notas

- El acceso se hacía por SSH sobre Tailscale.
- La cuenta `root` no se usaba para la operación normal.

---

## 10. Qué significa para modelos de IA

| Recurso | Valor | Consecuencia |
|---|---|---|
| RAM total | 3.76 GiB | Techo práctico: modelo + KV + runtime < 3 GiB |
| RAM libre | 2.2 GiB | Cabe un 1B Q4 con contexto 4K, sin lujos |
| CPU | 8 × A55 @1.4 GHz | Sin SIMD matrix acceleration dedicada; tokens/s bajos |
| GPU | Mali Valhall sin compute | No acelera LLM |
| NPU | Sin driver/runtime | No acelera LLM |
| Disco | microSD 17 GB libres | Caben 3–5 GGUF pequeños; I/O lento |
| Red | 100 Mbps | Descargas de modelos lentas |
| Térmica | 47 °C idle | Vigilar throttling en corridas largas |

### Presupuesto de memoria realista

```
Modelo Q4_K_M 1B ............ ~0.7–0.9 GB
KV cache 4K–8K .............. ~0.1–0.3 GB
Runtime + buffers ........... ~0.3–0.5 GB
Total ....................... ~1.1–1.7 GB
```

Con 2.2 GiB libres, un 1B Q4 entra. Aun así, cuanto más pequeño el modelo y más
corto el contexto, más estable la latencia.

### Recomendación de configuración

- Hilos: 8 (o 6 si se quiere dejar aire al sistema).
- Contexto: 4096–8192 tokens. No usar 32K/256K: el KV cache se come la RAM.
- Cuantización: Q4_K_M. Q8_0 solo si sobra memoria.
- Gobernador: `performance` durante la medición, `ondemand` después.

---

## 11. Cómo se levantó este inventario

Todo fue lectura, sin instalar nada:

```bash
# identificación
cat /etc/orangepi-release
tr '\0' ' ' < /proc/device-tree/model
tr '\0' ' ' < /proc/device-tree/compatible

# CPU / memoria / disco
lscpu
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_available_frequencies
free -h
lsblk -d -o NAME,SIZE,ROTA,MODEL,SERIAL

# GPU / NPU
ls /proc/device-tree/soc@3000000/
ls -l /dev/npu* /dev/dri/*
lsmod | egrep -i 'npu|mali|gpu'
ls -R /lib/modules/$(uname -r)/kernel/bsp/drivers/npu

# red
ip -brief addr
tailscale ip -4
cat /sys/class/net/eth0/speed

# térmica
for z in /sys/class/thermal/thermal_zone*; do cat $z/type $z/temp; done

# software
docker --version
docker ps
docker stats --no-stream
```
