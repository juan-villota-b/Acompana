# Puesta en marcha

## Requisitos

- Python 3.11 y `uv` (o `venv` + pip).
- Ollama instalado y corriendo en el equipo.
- `ffmpeg`, `git`, `curl`, `unzip`, `bzip2`.
- Cámara y micrófono accesibles desde el navegador.
- Para visión: los dos ONNX en `models/vision/`.

## 1. Dependencias

```bash
make install
```

Crea `.venv` e instala `requirements.txt`.

## 2. Modelos de visión y voz

```bash
make models
```

Descarga Vosk small, Piper y copia los ONNX de visión. Si falta un artefacto,
colócalo manualmente en `models/vision/`.

## 3. Ollama

```bash
ollama pull eco-lfm2.5:latest
# alternativa:
ollama pull llama3.2:3b
export OLLAMA_MODEL=llama3.2:3b
```

Verifica:

```bash
curl http://127.0.0.1:11434/api/tags
```

## 4. Arrancar

```bash
make run
```

Abre `http://127.0.0.1:8010`. Si el puerto está ocupado:

```bash
ACOMPANA_PORT=8011 make run
```

## 5. Tests

```bash
make test
```

La suite cubre API, agente, router, multi-orden, billetera, gastos, conteo,
recordatorios, visión, chats, métricas y web.

## Docker

```bash
docker compose up --build
```

El contenedor usa `host.docker.internal:11434` para llegar a Ollama en el host.
En Linux se agrega `host-gateway` en `docker-compose.yml`.

## systemd

```bash
bash scripts/install_systemd_user.sh
```

Instala `acompania-app.service`. Ollama se gestiona aparte (`ollama serve` o su
propio servicio). No hay unidad de llama.cpp.

## Variables

```bash
export ACOMPANA_HOST=127.0.0.1
export ACOMPANA_PORT=8010
export ACOMPANA_DATA=$PWD/data
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export OLLAMA_MODEL=eco-lfm2.5:latest
export VOSK_MODEL=$PWD/models/voice/vosk-model-small-es-0.42
```

## Problemas comunes

- **Ollama no responde**: `ollama serve` y revisa `/api/tags`; la app usa
  fallback local si no está.
- **No hay cámara**: el navegador exige HTTPS o `localhost`.
- **Vosk no carga**: revisa `VOSK_MODEL` y que exista `am/final.mdl`.
- **No hay visión**: faltan los dos ONNX en `models/vision/`.
- **Puerto ocupado**: cambia `ACOMPANA_PORT` o detén el proceso anterior.
