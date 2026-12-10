# Guía de instalación y comandos

Esta guía deja Acompaña funcionando desde cero en otra PC. Está pensada para
Linux x86_64 (probado en Ubuntu 26.04). macOS funciona de forma experimental y
Windows se usa a través de **WSL2** con Ubuntu.

> **Todo es local.** La app no usa nube, CDN ni Ollama. Docker es opcional y
> solo empaqueta el mismo runtime local. La única conexión a internet ocurre al
> clonar el repositorio y al descargar modelos con `make models` o al construir
> la imagen.

## 1. Requisitos

| Componente | Mínimo | Recomendado |
|---|---|---|
| CPU | 4 núcleos x86_64 | 6 núcleos o más |
| RAM | 8 GB | 16 GB |
| Disco libre | 5 GB | 8 GB |
| Cámara | 720p | 1080p con buena luz |
| Micrófono | Cualquiera | Con cancelación de eco |
| Navegador | Chrome/Chromium/Brave/Firefox reciente | Chrome o Brave |
| Sistema | Ubuntu 22.04+/Debian 12+ | Ubuntu 24.04/26.04 |

La cámara y el micrófono se piden por `getUserMedia`, que exige **localhost** o
**HTTPS**. No abras la app por la IP de la LAN sin HTTPS.

## 2. Dependencias del sistema

### Ubuntu / Debian / WSL2 Ubuntu

```bash
sudo apt update
sudo apt install -y \
  git curl ca-certificates unzip bzip2 cmake build-essential \
  libssl-dev zlib1g-dev libzstd-dev \
  ffmpeg tesseract-ocr tesseract-ocr-spa \
  libsndfile1 libgomp1 libglib2.0-0 libespeak-ng1 espeak-ng-data
```

### Fedora

```bash
sudo dnf install -y \
  git curl ca-certificates unzip bzip2 cmake gcc-c++ make \
  openssl-devel zlib-devel libzstd-devel \
  tesseract tesseract-langpack-spa libsndfile libgomp glib2 espeak-ng
```

Si `ffmpeg` no aparece, habilitá RPM Fusion y repetí:

```bash
sudo dnf install -y \
  "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm"
sudo dnf install -y ffmpeg
```

### Arch Linux

```bash
sudo pacman -S --needed \
  git curl ca-certificates unzip bzip2 cmake base-devel \
  openssl zlib zstd \
  ffmpeg tesseract tesseract-data-spa libsndfile glib2 espeak-ng
```

### macOS (experimental)

```bash
brew install git curl unzip bzip2 cmake ffmpeg tesseract espeak-ng glib libomp
```

En macOS no hay `systemd`: usá `make run` y omití la sección de servicios.

### Windows

Instalá WSL2 con Ubuntu y seguí los comandos de Ubuntu dentro de WSL:

```powershell
wsl --install -d Ubuntu-24.04
```

El navegador queda en Windows y abre `http://localhost:8010`; la app y la
inferencia corren dentro de WSL. Windows nativo no está soportado.

## 3. Instalar `uv`

`uv` crea el entorno de Python 3.11 y resuelve las dependencias.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uv --version
```

Si `uv` no aparece, cerrá y abrí la terminal, o agregá `~/.local/bin` al `PATH`.

## 4. Clonar el repositorio

Con HTTPS:

```bash
git clone https://github.com/juan-villota-b/Acompana.git
cd Acompana
```

Con SSH, si ya tenés la clave configurada:

```bash
git clone git@github.com:juan-villota-b/Acompana.git
cd Acompana
```

## 5. Instalar la app

```bash
make install
```

Esto crea `.venv/` con Python 3.11 e instala `requirements.txt`.

## 6. Descargar los modelos

```bash
make models
```

Descarga y prepara:

| Modelo | Tamaño aproximado | Destino |
|---|---:|---|
| Vosk español pequeño | 58 MB | `models/voice/vosk-model-small-es-0.42/` |
| Piper `es_MX-ald-medium` | 79 MB | `models/voice/vits-piper-es_MX-ald-medium/` |
| Tesseract español | 2 MB | `models/ocr/spa.traineddata` |
| LFM2.5-1.2B-Instruct Q4_0 | 696 MB | `models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf` |
| Detector de billetes | 9,5 MB | `models/vision/billetes_detector.onnx` |
| Clasificador de denominación | 6 MB | `models/vision/billetes_classifier.onnx` |

Los dos ONNX de visión ya vienen en `training/*/artifacts/` y `make models` los
copia a `models/vision/`. Si falta alguno, el script termina con un error claro.

Para priorizar precisión de voz con el modelo Vosk grande (1,4 GB comprimido,
2,3 GB en disco):

```bash
make models-large
```

## 7. Compilar `llama-server`

Solo la primera vez (o cuando cambie el commit fijado de `llama.cpp`):

```bash
make build-llama
```

Clona `vendor/llama.cpp`, lo compila en modo Release y deja el binario en
`vendor/llama.cpp/build/bin/llama-server`. Tarda varios minutos.

Si la PC tiene poca RAM y la compilación se corta:

```bash
LLAMA_JOBS=2 make build-llama
```

## 8. Ejecutar

```bash
make run
```

Abre **http://127.0.0.1:8010** y arranca `llama-server` en
`127.0.0.1:8080` si todavía no está corriendo. `Ctrl+C` detiene la app y el
servidor que haya levantado `make run`.

En el navegador:

1. Permití cámara y micrófono.
2. Pulsá **Iniciar cámara**.
3. Pulsá **Manos libres** y decí **“Acompaña”** seguido de la orden.

Opciones útiles:

```bash
ACOMPANA_PORT=8011 make run          # otro puerto
VOSK_MODEL=/ruta/al/modelo make run  # forzar un modelo Vosk
```

Si existe `models/voice/vosk-model-es-0.42`, `make run` lo usa automáticamente;
si no, usa el modelo pequeño.

## 9. Windows con Docker Desktop (alternativa)

Docker es opcional: empaqueta la app y los modelos en un contenedor Linux local.
La inferencia sigue en tu PC; el navegador de Windows captura cámara y
micrófono y envía los datos al contenedor por `localhost`.

### Requisitos

- Windows 10/11 de 64 bits.
- Docker Desktop con backend **WSL2**.
- 8 GB de RAM (16 GB recomendado) y ~12 GB de disco libre: la imagen final ronda 5,5 GB y el build usa caché adicional.
- Chrome, Edge o Brave en Windows.

### Instalación

1. Instalá Docker Desktop y activá **Settings → General → Use the WSL 2 based engine**.
2. En **Settings → Resources → WSL Integration**, habilitá tu distro Ubuntu.
3. Abrí WSL2 y cloná el repo **dentro del home de WSL** (no en `/mnt/c`, para
   mejor rendimiento y scripts sin CRLF):

```bash
wsl
git config --global core.autocrlf input
git clone https://github.com/juan-villota-b/Acompana.git
cd Acompana
```

Si preferís PowerShell, también funciona; en ese caso definí las variables de
entorno con `$env:NOMBRE=valor` antes de `docker compose`.

4. Construí y levantá:

```bash
docker compose up --build
```

La primera vez tarda 15–30 min: descarga la imagen base, instala dependencias,
compila `llama-server` y descarga ~850 MB de modelos. La imagen final ronda
5,5 GB. Las siguientes veces arranca en segundos.

5. Abrí **http://localhost:8010** en Windows y permití cámara y micrófono.

> No uses la IP de WSL (`172.x.x.x`) para la cámara: `getUserMedia` exige
> `localhost` o HTTPS. El navegador corre en Windows y accede a los dispositivos
> de Windows; el contenedor solo recibe los flujos.

### Datos, logs y actualización

```bash
docker compose logs -f acompania
docker compose down
docker compose up --build -d
```

Los chats, ajustes y el conteo viven en el volumen del proyecto (por ejemplo
`acompana_acompania-data`). Para respaldarlos, con el contenedor levantado:

```bash
docker compose cp acompania:/app/data ./data-backup
```

Para borrar todo el estado (¡incluye chats y conteo!):

```bash
docker compose down -v
```

### Puerto ocupado

Si 8010 ya está en uso en Windows:

```bash
ACOMPANA_PORT=18010 docker compose up --build
```

En PowerShell:

```powershell
$env:ACOMPANA_PORT=18010
docker compose up --build
```

### Modelo Vosk grande

El contenedor usa el Vosk pequeño por defecto. Para incluir el grande:

```bash
ACOMPANA_VOSK_LARGE=1 docker compose build
docker compose up
```

El modelo grande añade ~2,3 GB a la imagen y ~2–4 GB de RAM en ejecución.

### Hilos de llama.cpp

El contenedor usa 6 hilos por defecto. Si tu CPU tiene menos núcleos:

```bash
LLAMA_THREADS=4 docker compose up
```

### Notas

- El contenedor es **CPU only**; no necesita GPU ni drivers NVIDIA.
- Docker no recibe acceso directo a la cámara: la captura la hace el navegador
  de Windows y llega por WebSocket.
- En Linux o macOS el mismo `docker compose up --build` funciona; en macOS el
  rendimiento puede ser menor.

## 10. Servicios de usuario (opcional, recomendado)

Para que la app y `llama-server` queden corriendo y se reinicien solos:

```bash
bash scripts/install_systemd_user.sh
```

El script detecta la ruta actual del repositorio, genera las unidades en
`~/.config/systemd/user/`, hace copia de las anteriores y activa:

- `acompania-llama.service`
- `acompania-app.service`

Comprobar:

```bash
systemctl --user status acompania-llama acompania-app
journalctl --user -u acompania-app -f
curl -s http://127.0.0.1:8010/api/health
```

Para que arranquen al encender la PC sin iniciar sesión gráfica:

```bash
loginctl enable-linger "$USER"
```

Si tu CPU tiene menos de 6 núcleos, ajustá `-t 6 -tb 6` en
`acompania-llama.service` (por ejemplo, `-t 4 -tb 4`) antes de activarlo.

El servicio usa por defecto el Vosk pequeño. Para usar el grande, editá
`~/.config/systemd/user/acompania-app.service` y cambiá:

```ini
Environment=VOSK_MODEL=/ruta/a/Acompana/models/voice/vosk-model-es-0.42
```

por la ruta absoluta de tu repositorio y el modelo grande; después:

```bash
systemctl --user daemon-reload
systemctl --user restart acompania-app
```

## 11. Verificar la instalación

```bash
curl -s http://127.0.0.1:8010/api/health | python3 -m json.tool
curl -s http://127.0.0.1:8080/health
make test
```

En `/api/health` los cinco modelos deben decir `"ready": true`:

- `vision`
- `asr`
- `tts`
- `ocr`
- `agent`

También podés ejecutar el autodiagnóstico desde **Métricas → Autodiagnóstico**
o decir **“Acompaña, autodiagnóstico”**.

## 12. Actualizar

```bash
git pull --ff-only
make install          # si cambiaron las dependencias
make models           # si cambió la lista de modelos
make build-llama      # si cambió el commit de llama.cpp
systemctl --user restart acompania-app acompania-llama
```

Si usás `make run`, reiniciá el proceso con `Ctrl+C` y `make run` de nuevo.

## 13. Datos y copias de seguridad

- `data/` guarda chats, métricas, ajustes, conteo, recordatorios y gastos.
  Está **ignorado por git** y nunca se sube.
- `models/` y `vendor/` también están ignorados; se regeneran con
  `make models` y `make build-llama`.
- Para mover la app a otra PC conservando el historial, copiá `data/`:

```bash
tar -czf acompania-data-$(date +%F).tar.gz data/
```

- Para empezar de cero, mové o borrá `data/` con la app detenida.

## 14. Problemas comunes

### `make models` dice que falta un ONNX

Verificá que existan:

```bash
ls -lh training/detector/artifacts/billetes_detector.onnx
ls -lh training/classifier/artifacts/billetes_classifier.onnx
```

Si el clon no los trae, colocalos manualmente en esas rutas y repetí
`make models`.

### `make build-llama` falla

```bash
sudo apt install -y cmake build-essential libssl-dev zlib1g-dev libzstd-dev   # Ubuntu/Debian
rm -rf vendor/llama.cpp
LLAMA_JOBS=2 make build-llama
```

### `llama-server` no responde en 8080

```bash
tail -n 100 logs/llama-server.log
curl -s http://127.0.0.1:8080/health
```

Si el puerto está ocupado, detené el proceso anterior o cambiá el puerto en
`scripts/run_mvp.sh` y en `LLM_BASE_URL`.

### La cámara o el micrófono no aparecen

- Abrí `http://127.0.0.1:8010`, no la IP de la LAN.
- Revisá los permisos del sitio en el navegador.
- En Brave, el escudo puede bloquear cámara/micrófono; permitilos para el sitio.
- En Windows, revisá **Configuración → Privacidad y seguridad → Cámara /
  Micrófono → Permitir que las aplicaciones de escritorio accedan**.
- Cerrá otras apps que estén usando la cámara.

### Error de `libsndfile` o `libgomp`

```bash
sudo apt install -y libsndfile1 libgomp1        # Ubuntu/Debian
sudo dnf install -y libsndfile libgomp          # Fedora
```

### El servicio no arranca

```bash
systemctl --user status acompania-app --no-pager
journalctl --user -u acompania-app -n 80 --no-pager
```

Revisá que las rutas de `WorkingDirectory`, `ExecStart` y `VOSK_MODEL` apunten a
tu repositorio. Si moviste el proyecto, volvé a ejecutar:

```bash
bash scripts/install_systemd_user.sh
```

### El puerto 8010 está ocupado

```bash
ss -ltnp | grep 8010
ACOMPANA_PORT=8011 make run
```

## 15. Referencia rápida de comandos

| Comando | Qué hace |
|---|---|
| `make install` | Crea `.venv` e instala dependencias Python. |
| `make models` | Descarga Vosk, Piper, OCR y LLM; copia los ONNX de visión. |
| `make models-large` | Descarga el Vosk grande (1,4 GB). |
| `make build-llama` | Compila `llama-server`. |
| `make run` | Levanta llama.cpp y la app en `127.0.0.1:8010`. |
| `make test` | Ejecuta la suite de pruebas. |
| `make smoke` | Prueba de humo de voz (requiere modelos y `ffmpeg`). |
| `docker compose up --build` | Construye y levanta el contenedor local. |
| `docker compose down` | Detiene el contenedor (conserva el volumen de datos). |
| `docker compose logs -f acompania` | Logs del contenedor en vivo. |
| `docker compose cp acompania:/app/data ./data-backup` | Copia los datos del contenedor a una carpeta local. |
| `bash scripts/install_systemd_user.sh` | Instala y activa los servicios de usuario. |
| `bash scripts/install_systemd_user.sh --dry-run` | Genera las unidades en un directorio temporal sin activarlas. |
| `curl -s http://127.0.0.1:8010/api/health` | Estado de los cinco modelos. |
| `journalctl --user -u acompania-app -f` | Logs de la app en vivo. |

## 16. Estructura mínima después de instalar

```text
Acompana/
├── .venv/                         # make install
├── models/
│   ├── vision/                    # make models
│   ├── voice/                     # make models
│   ├── ocr/                       # make models
│   └── llm/                       # make models
├── vendor/llama.cpp/build/bin/    # make build-llama
├── data/                          # se crea al usar la app
├── logs/                          # se crea al usar make run
├── Dockerfile                     # opcional, para docker compose
└── docker-compose.yml             # opcional, para docker compose
```

Con eso, cualquier PC compatible puede levantar Acompaña sin depender de esta
máquina.
