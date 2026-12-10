<p align="center">
  <img src="docs/images/icon.svg" width="88" alt="Acompaña" />
</p>

<h1 align="center">Acompaña</h1>

<p align="center">
  Asistente web local para personas con baja visión: cámara para leer billetes, voz en español,
  conteo de efectivo, billetera, recordatorios y conversación. Sin nube y sin OCR.
</p>

<p align="center">
  <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white" />
  <img alt="Ollama" src="https://img.shields.io/badge/Ollama-local-000000?logo=ollama&logoColor=white" />
  <img alt="ONNX Runtime" src="https://img.shields.io/badge/ONNX%20Runtime-local-005CED?logo=onnx&logoColor=white" />
  <img alt="PWA" src="https://img.shields.io/badge/PWA-instalable-5A0FC8?logo=pwa&logoColor=white" />
  <img alt="Tests" src="https://img.shields.io/badge/tests-124%20passed-2E7D32" />
  <img alt="MIT" src="https://img.shields.io/badge/código-MIT-blue" />
</p>

## Capturas

<p align="center">
  <img src="docs/images/web-now.png" width="68%" alt="Pantalla principal de Acompaña" />
  <img src="docs/images/web-settings.png" width="30%" alt="Ajustes de Acompaña" />
</p>

## Qué hace

| Área | Detalle |
|---|---|
| **Billetes** | Detector + clasificador ONNX de 7 denominaciones, sin OCR. |
| **Conteo** | Suma el billete que está delante, deshace, reinicia y cierra el conteo. |
| **Billetera** | Efectivo inicial, compras, saldo e historial de aperturas. |
| **Gastos** | Anota compras, consulta el total y la lista del día. |
| **Recordatorios** | Recordatorios, alarmas y temporizadores locales. |
| **Voz** | Tecla Hablar: Vosk escucha solo mientras está presionada y Piper responde. |
| **Conversación** | Ollama local para charla; nunca decide dinero, hora, conteo ni recordatorios. |
| **Router** | El mismo modelo TF-IDF de 32 clases que Eco Android. |
| **Multi-orden** | “Dime la hora y anota cinco mil en pan”. |
| **Accesibilidad** | Interfaz con foco visible, atajos, lectura de pantalla y tecla Hablar de mantener presionado. |
| **PWA** | Instalable desde el navegador; funciona en la red local. |

## Cómo está pensado

```text
Navegador (cámara, micrófono, PWA)
        │  HTTP / WebSocket
        ▼
FastAPI ──► AgentEngine ──► AgentRouter determinístico
        │                 └► IntentRouter TF-IDF (modelo de Eco Android)
        │                 └► Ollama (solo conversación)
        ├── Visión ONNX (billetes)
        ├── Vosk + Piper (voz)
        └── Stores JSON locales (chats, gastos, billetera, recordatorios)
```

- **Lo crítico es determinístico**: hora, dinero, conteo, vueltas, billetera y
  recordatorios no pasan por el LLM.
- **El router solo elige la tool**. Si duda, pregunta.
- **Sin OCR**: se retiró Tesseract y la ruta “leer texto”.
- **Ollama es opcional para la conversación**: si no está disponible, el
  asistente responde con un fallback local sin inventar acciones.

## Inicio rápido

Requisitos: Python 3.11, Ollama, `ffmpeg` y los modelos de visión/voz.

```bash
# 1. Modelo de conversación local
ollama pull eco-lfm2.5:latest
# o el modelo que prefieras:
# export OLLAMA_MODEL=llama3.2:3b

# 2. Dependencias y modelos de visión/voz
make install
make models

# 3. Arrancar
make run
# http://127.0.0.1:8010
```

Variables útiles:

```bash
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export OLLAMA_MODEL=eco-lfm2.5:latest
export ACOMPANA_HOST=127.0.0.1
export ACOMPANA_PORT=8010
```

También hay `docker compose up` con Ollama en el host. La app es local: la
cámara y el micrófono se capturan en el navegador y se envían al servidor de la
misma máquina.

## Router y dataset

- Modelo: `app/nlu/intent_model.json` (32 clases, 18.000 features, 5,2 MB).
- Mismas features que `IntentRouter.kt`: palabras + n-gramas de caracteres 3–5.
- Dataset: 75.033 ejemplos; 54,4 % limpios/parafraseados y 45,6 % ruido ASR.
- Métricas: 99,38 % held-out limpio/ASR, 97,38 % test ASR, 96,57 % test difícil.
- Multi-orden: `app/multi.py`, con protección de números y horas.

## Privacidad

- Cámara, micrófono, texto, gastos y recordatorios se procesan en el equipo.
- Ollama corre en el mismo PC; no se usa una API en la nube.
- No hay cuentas, analytics, publicidad ni telemetría.
- El navegador solo carga recursos locales; no hay CDN ni fuentes externas.

Ver [docs/architecture.md](docs/architecture.md) y
[docs/models.md](docs/models.md).

## Documentación

| Documento | Contenido |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Capas, flujo y stores. |
| [docs/setup.md](docs/setup.md) | Instalación, modelos y systemd. |
| [docs/models.md](docs/models.md) | Visión, Vosk, Piper y Ollama. |
| [docs/embedded.md](docs/embedded.md) | Orange Pi y modo quiosco. |
| [docs/metrics.md](docs/metrics.md) | Métricas y evaluación. |
| [docs/qa-results/](docs/qa-results/) | Evidencia de pruebas. |

## Estado

- Versión **1.0.0**.
- **124 tests** en verde.
- Probado en este PC con cámara web, Vosk, Piper y Ollama.
- El backend usa la misma lógica de router y tools que Eco Android; la voz web
  sigue con Vosk/Piper y la app Android usa Moonshine/sherpa-onnx.

## Licencia

Código MIT (ver [LICENSE](LICENSE)). Modelos y dependencias: ver
[NOTICE.md](NOTICE.md).
