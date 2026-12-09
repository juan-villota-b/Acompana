# Acompaña en un equipo embebido

Objetivo: una caja pequeña, sin internet, con cámara, micrófono y altavoz, que
arranque en modo quiosco y deje a la persona pulsar **Manos libres** y hablar.
La app ya es local y no usa CDN; este documento describe el despliegue en una
Orange Pi 5, Raspberry Pi 5 u otro ARM64 con 8 GB de RAM.

> Las cifras de latencia del proyecto se midieron en el PC de desarrollo. No son
> un benchmark del embebido: hay que medirlas en el equipo final.

## Hardware recomendado

| Pieza | Recomendación |
|---|---|
| Placa | Orange Pi 5 / 5B (8 GB) o Raspberry Pi 5 (8 GB). |
| Almacenamiento | microSD A2 64 GB o, mejor, SSD NVMe/USB 3. |
| Cámara | USB UVC 1080p con enfoque fijo o módulo CSI compatible. |
| Micrófono | USB con cancelación de eco o array; evitar el micrófono del monitor. |
| Altavoz | USB o jack 3.5 con volumen fijo; probar con `Probar voz`. |
| Pantalla | Opcional; 1024×600 o 1280×800 para el quiosco. |
| Alimentación | Fuente estable de 5 V/5 A; un corte de audio arruina la experiencia. |
| Refrigeración | Disipador/ventilador; la inferencia sostenida calienta. |

## Software

- Ubuntu 24.04 ARM64 o Raspberry Pi OS 64-bit.
- Python 3.11, `uv`, CMake, compilador C++, FFmpeg y Tesseract con `spa`.
- `onnxruntime` CPU, `vosk`, `piper-tts`, `opencv-python-headless`.
- `llama.cpp` compilado para ARM64 (`-march=native` si el equipo es fijo).
- Brave/Chromium en modo quiosco.

Tamaño actual de artefactos en el PC de desarrollo:

| Componente | Tamaño aproximado |
|---|---:|
| Vosk large `es-0.42` | 2,3 GB en disco + 1,4 GB de zip |
| LFM2.5-1.2B Q4_0 | 664 MB |
| Visión (detector + clasificador) | 25 MB |
| OCR `spa` | 2,2 MB |
| `llama-server` | 32 MB |
| Datos de la app | < 1 MB típico |

Con Vosk small el conjunto baja mucho. Para una caja de 4 GB, usar el modelo
small; para 8 GB, el large mejora la transcripción.

## Instalación

```bash
sudo apt update
sudo apt install -y python3.11 python3.11-venv git cmake build-essential \
  ffmpeg tesseract-ocr tesseract-ocr-spa libasound2-dev portaudio19-dev

sudo mkdir -p /opt/acompania
sudo chown "$USER":"$USER" /opt/acompania
# Copiar el proyecto (sin .venv, models ni vendor compilado) a /opt/acompania
cd /opt/acompania
make install
make models          # o copiar models/ desde el PC de desarrollo
make build-llama
make test
```

Copiar los modelos ya descargados evita depender de internet en el taller:

```bash
rsync -av --progress models/ usuario@orange-pi:/opt/acompania/models/
rsync -av --progress vendor/llama.cpp/build/bin/llama-server \
  usuario@orange-pi:/opt/acompania/vendor/llama.cpp/build/bin/
```

## Servicios systemd

Los archivos están en `deploy/`:

- `acompania.service`: FastAPI en `127.0.0.1:8010`.
- `llama.service`: `llama-server` en `127.0.0.1:8080` (el watchdog de la app
  también lo reinicia si el puerto deja de responder).
- `acompania-kiosk.service`: Brave en modo quiosco contra `127.0.0.1:8010`.

```bash
sudo cp deploy/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now llama.service acompania.service
sudo systemctl enable --now acompania-kiosk.service
```

Comprobar:

```bash
curl -s http://127.0.0.1:8010/api/health | python3 -m json.tool
curl -s http://127.0.0.1:8010/api/self-test | python3 -m json.tool
journalctl -u acompania -f
```

## Micrófono y HTTPS: la trampa principal

`getUserMedia` solo funciona en un **contexto seguro**:

- `http://127.0.0.1:8010` y `http://localhost:8010` son seguros.
- `http://192.168.1.50:8010` **no** lo es: el micrófono y la cámara quedan
  bloqueados.

Por eso el quiosco debe abrir `http://127.0.0.1:8010`, no la IP de la red. Si se
quiere controlar desde un teléfono en la misma LAN, hay dos opciones:

1. Túnel SSH: `ssh -L 8010:127.0.0.1:8010 usuario@orange-pi` y abrir
   `http://127.0.0.1:8010` en el teléfono.
2. HTTPS local con Caddy y un certificado de confianza instalado en el
   teléfono. No usar un certificado autofirmado sin instalar la CA: el navegador
   seguirá bloqueando el micrófono.

Brave en quiosco puede auto-conceder permisos con
`--use-fake-ui-for-media-stream` (el flag engaña el diálogo, no el hardware).
Es aceptable en un equipo dedicado; documentar que la cámara y el micrófono
quedan siempre disponibles para la app.

## Modo quiosco

`deploy/kiosk.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
export DISPLAY=:0
xset s off || true
xset -dpms || true
exec brave-browser \
  --kiosk \
  --no-first-run \
  --no-default-browser-check \
  --user-data-dir="$HOME/.config/acompania-kiosk" \
  --use-fake-ui-for-media-stream \
  --autoplay-policy=no-user-gesture-required \
  --app=http://127.0.0.1:8010/
```

Notas:

- `--kiosk` oculta la barra y evita que la persona salga sin querer.
- `--app` abre sin pestañas; el botón Atrás no existe.
- `--autoplay-policy=no-user-gesture-required` permite que los recordatorios
  suenen sin un clic, pero la app sigue necesitando un gesto para abrir el
  micrófono la primera vez (decisión del navegador).
- Para reiniciar la sesión si el navegador se cuelga, usar
  `Restart=always` en el servicio y un watchdog de salud.

## Audio

```bash
arecord -l                 # micrófonos
aplay -l                   # altavoces
speaker-test -t wav -c 1   # prueba de salida
arecord -d 5 -f cd /tmp/prueba.wav && aplay /tmp/prueba.wav
```

En PipeWire/ALSA, fijar el dispositivo por defecto o usar `.asoundrc`. La app
usa el dispositivo por defecto del navegador; se puede seleccionar otro en
Ajustes si se añade el selector de dispositivo (pendiente).

## Rendimiento y energía

- Visión: 6 fps por defecto; bajar a 4 o 2 fps en Ajustes o con **modo bajo
  consumo**. La latencia de un frame en el PC fue 79–108 ms; en ARM puede ser
  2–5× mayor.
- LLM: `-t 6 -tb 6 -ngl 0` para CPU. Si la placa tiene NPU/GPU, compilar
  `llama.cpp` con el backend correspondiente y ajustar `-ngl`.
- Vosk large: ~2–4 GB de RAM. En 4 GB usar small.
- Temperatura: el diagnóstico muestra `temperature_c`; si supera 80 °C, bajar
  fps o mejorar refrigeración.
- Almacenamiento: `metrics.jsonl` puede crecer; rotar o borrar desde Métricas.
  `chats.json` está limitado a 1.000 chats.

## Actualización

1. Copiar el nuevo código a `/opt/acompania` sin tocar `data/` ni `models/`.
2. `make install` si cambian dependencias.
3. `sudo systemctl restart acompania.service`.
4. Ejecutar `/api/self-test` y una llamada de voz real.
5. Si cambia el contrato de modelos, actualizar `models/` y reiniciar
   `llama.service`/`acompania.service`.

## Lista de aceptación en el embebido

- [ ] La app arranca sola y abre en quiosco contra `127.0.0.1`.
- [ ] `5 de 5 modelos listos` en la barra superior.
- [ ] Autodiagnóstico 10/10.
- [ ] Manos libres abre el micrófono y responde “¿qué hora es?”.
- [ ] La cámara reconoce 20.000 y 10.000 a 30 cm con luz normal.
- [ ] Un billete lejano pide acercarse en vez de decir 5.000.
- [ ] El audio se oye a volumen útil y se puede detener.
- [ ] La guía se puede repetir y se oye.
- [ ] Los chats quedan separados y exportan a CSV.
- [ ] Métricas muestran visión, agente, ASR, TTS y manos libres.
- [ ] Reinicio de energía: los datos y ajustes persisten.
- [ ] Sin internet: la app sigue funcionando.
- [ ] Temperatura estable tras 30 minutos de uso.
