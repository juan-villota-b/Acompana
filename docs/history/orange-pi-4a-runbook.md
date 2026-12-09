# Runbook — acceso y ejecución futura (histórico)

> Notas históricas de la placa de optimización. No forman parte del arranque
> normal del producto.

Todo lo de aquí está **documentado, no ejecutado**. El único cambio hecho en la
placa fue detener los contenedores `tam-*` para liberar RAM.

---

## 1. Entrar

> Los datos concretos de red, usuario y llaves se omiten de esta copia pública.
> Usá tus propias credenciales y la dirección de la placa en tu red.

```bash
ssh usuario@host-de-la-placa
```

- Host: `orange-server`
- Vía: Tailscale
- Llave: ED25519 configurada en el equipo de trabajo

Comprobación rápida:

```bash
hostname
free -h
docker ps -a
```

---

## 2. Estado que dejamos

| Recurso | Estado |
|---|---|
| `tam-labs`, `tam-rag`, `tam-db` | Detenidos (Exited 0) |
| `billetes-lab` | Detenido desde hace 5 días |
| RAM disponible | ~2.2 GiB |
| Ollama | No instalado |
| llama.cpp | No instalado |
| Modelos | Ninguno descargado |
| Carpeta `~/ai-bench` | Creada y borrada; no queda |

### Volver a levantar los servicios

```bash
docker start tam-db
docker start tam-rag
docker start tam-labs
```

O desde el proyecto Compose original:

```bash
cd /srv/apps/tam-labs
docker compose up -d
```

> El proyecto Compose se llama `tam-labs` y vive en `/srv/apps/tam-labs`.

---

## 3. Antes de medir

```bash
# 1. confirmar que no hay contenedores consumiendo RAM
docker ps

# 2. fijar el gobernador en performance
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor

# 3. ver RAM y temperatura
free -h
for z in /sys/class/thermal/thermal_zone*; do
  echo "$(cat $z/type): $(cat $z/temp)"
done
```

Al terminar, devolver el gobernador:

```bash
echo ondemand | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
```

---

## 4. Runtime recomendado: llama.cpp

Ventajas en esta placa: un solo proceso, control total de cuantización, sin
contenedor y sin servidor extra. Requiere `cmake`, que **no está instalado**.

### Instalación (cuando lo decidas)

```bash
sudo apt update
sudo apt install -y build-essential cmake git libcurl4-openssl-dev
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp
cd ~/llama.cpp
cmake -B build -DGGML_NATIVE=ON -DGGML_OPENMP=ON
cmake --build build -j8
```

> Verificar que la versión clonada soporte la arquitectura `qwen35`. Si no,
> actualizar antes de compilar.

### Servir Qwen3.5 0.8B

```bash
~/llama.cpp/build/bin/llama-server \
  -hf unsloth/Qwen3.5-0.8B-GGUF:Q4_K_M \
  --host 127.0.0.1 --port 8080 \
  -c 4096 -t 8 --jinja
```

> Comprobar el nombre exacto del archivo GGUF en el repo de UnsLoth; el tag
> `Q4_K_M` pesa ~0.5 GB. Evitar el tag de Ollama, que es Q8_0 + visión + drafter
> y pesa 1.2–1.3 GB.

### Servir LFM2.5 1.2B

```bash
~/llama.cpp/build/bin/llama-server \
  -hf LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M \
  --host 127.0.0.1 --port 8080 \
  -c 4096 -t 8 --jinja
```

### Servir Qwen3 0.6B

```bash
~/llama.cpp/build/bin/llama-server \
  -hf unsloth/Qwen3-0.6B-GGUF:Q4_K_M \
  --host 127.0.0.1 --port 8080 \
  -c 4096 -t 8 --jinja
```

`llama-server` imprime al final de cada respuesta los tiempos de `prompt eval` y
`eval`; de ahí salen TTFT y tok/s. Anotarlos en la plantilla del arnés.

---

## 5. Alternativa: Ollama

> **No instalado y no descargado.** Se documenta solo para comparar facilidad de
> uso. Consume más RAM que llama.cpp y sus tags no siempre son los óptimos.

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3.5:0.8b-q8_0
ollama run qwen3.5:0.8b-q8_0
```

Para ver tiempos:

```bash
ollama run --verbose qwen3.5:0.8b-q8_0 "Hola"
```

> Qwen3.5 exige Ollama ≥ 0.17.5. El tag `0.8b` completo incluye visión y drafter;
> el tag `0.8b-q8_0` es más liviano.

---

## 6. Orden sugerido de corridas

1. Qwen3.5 0.8B Q4_K_M — contexto 4096, `think=false`.
2. LFM2.5 1.2B Instruct Q4_K_M.
3. Qwen3 0.6B Q4_K_M.
4. Granite 4.0 1B Q4_K_M (si el RSS se mantiene bajo 1.8 GB).
5. FunctionGemma 270M (solo como router).

Entre modelos: cerrar el servidor, esperar 60 s, verificar RAM y temperatura.

---

## 7. Problemas esperables

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| Empieza a swap y todo se frena | Modelo + KV > RAM libre | Bajar contexto a 2048 o usar Q4 más pequeño |
| `Killed` al cargar | OOM killer | Detener servicios, reducir contexto |
| Tokens/s cae con el tiempo | Throttling térmico | Revisar temperaturas; mejorar ventilación |
| `unknown model architecture: qwen35` | llama.cpp viejo | Actualizar el repo y recompilar |
| Descarga muy lenta | Ethernet a 100 Mbps | Es el límite físico; no hay gigabit |
| Se llena el disco | GGUF acumulados en una SD de 32 GB | Borrar modelos no usados |

---

## 8. Restaurar todo

```bash
# devolver gobernador
echo ondemand | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor

# levantar servicios
docker start tam-db tam-rag tam-labs

# comprobar
docker ps
free -h
```
