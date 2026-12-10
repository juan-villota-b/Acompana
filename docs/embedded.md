# Orange Pi / equipo embebido

Acompaña puede correr en una Orange Pi o mini PC Linux y abrirse en el navegador
del mismo equipo (quiosco) o de la red local.

## Requisitos

- Linux ARM64 o x86_64, 4 GB de RAM o más.
- Python 3.11, `ffmpeg`, `libsndfile`, `espeak-ng-data`.
- Ollama con un modelo pequeño (por ejemplo `eco-lfm2.5:latest`).
- Cámara y micrófono USB o CSI accesibles por el navegador.
- Modelos de visión y Vosk/Piper en `models/`.

## Instalación

```bash
git clone git@github.com:juan-villota-b/Acompana.git
cd Acompana
make install
make models
ollama pull eco-lfm2.5:latest
make run
```

Abre `http://127.0.0.1:8010`.

## Quiosco

El navegador debe abrir la pantalla Ahora en modo kiosco. En Chromium:

```bash
chromium --kiosk http://127.0.0.1:8010
```

La cámara requiere HTTPS o `localhost`; en la red local usa un proxy TLS o el
mismo equipo.

## systemd

```bash
bash scripts/install_systemd_user.sh
```

Queda `acompania-app.service` en el usuario. Ollama se instala y se habilita por
separado:

```bash
sudo systemctl enable --now ollama
```

## Rendimiento

- La visión ONNX usa CPU; ajusta `VISION_THREADS` según los núcleos.
- Ollama consume RAM y CPU; usa un modelo de 0.8B–1.2B para respuestas rápidas.
- Vosk small es el modelo recomendado para 4 GB; el large necesita más RAM.
- No uses el emulador Android para medir rendimiento del servidor.

## Datos

`data/` guarda chats, gastos, billetera, conteo, recordatorios y métricas.
Haz copia de `data/` y de `models/` antes de actualizar.
