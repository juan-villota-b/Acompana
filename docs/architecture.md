# Arquitectura

Acompaña es una aplicación web local con un backend FastAPI y una PWA. El
navegador captura cámara y micrófono; el servidor procesa visión, voz, router y
stores. La conversación abierta usa Ollama en el mismo equipo.

```text
Navegador (PWA)
  cámara · micrófono · UI accesible · WebSocket
        │
        ▼
FastAPI (app/main.py)
  /api/agent · /api/vision · /ws/asr · /api/tts · /api/wallet · /api/chats
        │
        ▼
Asistente (app/agent.py)
  AgentRouter determinístico ──► tools y stores
  IntentRouter TF-IDF ────────► tool elegida
  Ollama ─────────────────────► solo conversación
        │
        ├── Visión ONNX (detector + clasificador)
        ├── Vosk (ASR) + Piper (TTS)
        └── JSON locales (chats, gastos, billetera, recordatorios, métricas)
```

## Principios

1. **Lo crítico es determinístico.** Hora, dinero, conteo, vueltas, billetera y
   recordatorios se calculan en Python; Ollama no los decide.
2. **El router solo elige la tool.** Es el mismo modelo TF-IDF de 32 clases que
   Eco Android (`app/nlu/intent_model.json`). Si la confianza es baja, pregunta.
3. **Sin OCR.** Se retiró Tesseract y la ruta “leer texto”.
4. **Cada llamada es un chat.** Se guarda en `data/chats.json` con acción,
   fuente, latencia y estado.
5. **Todo es local.** Ollama escucha en `127.0.0.1:11434`; no hay API en la nube.

## Módulos

| Archivo | Responsabilidad |
|---|---|
| `app/main.py` | API HTTP/WebSocket, ciclo de vida, multi-orden y ejecución de acciones. |
| `app/agent.py` | Reglas determinísticas, router, Ollama y decisión final. |
| `app/nlu/router.py` | Inferencia TF-IDF + regresión logística. |
| `app/multi.py` | Splitter de órdenes concatenadas. |
| `app/wallet.py` | Efectivo inicial, movimientos, historial y saldo. |
| `app/online.py` | Clima (Open-Meteo) y noticias (Google News RSS). |
| `app/ledger.py` | Conteo de billetes, gastos y recordatorios. |
| `app/chats.py` | Chats, búsqueda y exportación. |
| `app/metrics.py` | Métricas locales. |
| `app/settings.py` | Ajustes persistentes. |
| `app/diagnostics.py` | RAM, CPU, disco, temperatura y modelos. |
| `app/selftest.py` | Prueba cerrada de visión, voz, asistente y stores. |
| `app/two_stage.py` | Pipeline ONNX de billetes. |
| `app/voice.py` | Vosk ASR y Piper TTS. |

## Flujo de una orden

1. El navegador envía texto a `POST /api/agent`.
2. `split_commands` detecta multi-orden.
3. Para cada cláusula, `LocalAgent.decide`:
   - intenta `_command_route` (reglas determinísticas);
   - si no, consulta `IntentRouter` y mapea la tool;
   - si es charla, llama a Ollama;
   - si duda, pide aclaración.
4. `main.py` ejecuta la acción contra el store correspondiente.
5. Se guarda un chat y una métrica; la UI recibe respuesta, `action` y estado.
6. En multi-orden se ejecutan las cláusulas en secuencia y se guarda un solo chat
   con acción `multi`.

## Stores

| Archivo | Contenido |
|---|---|
| `data/chats.json` | Chats y mensajes. |
| `data/expenses.json` | Gastos del día. |
| `data/wallet.json` | Apertura, movimientos e historial de billetera. |
| `data/ledger.json` | Conteo de billetes. |
| `data/reminders.json` | Recordatorios, alarmas y temporizadores. |
| `data/settings.json` | Ajustes de UI y visión. |
| `data/metrics.jsonl` | Eventos de métricas. |

## Configuración

| Variable | Default | Uso |
|---|---|---|
| `ACOMPANA_HOST` | `127.0.0.1` | Bind del servidor. |
| `ACOMPANA_PORT` | `8010` | Puerto HTTP. |
| `ACOMPANA_DATA` | `data/` | Directorio de datos. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama local. |
| `OLLAMA_MODEL` | `eco-lfm2.5:latest` | Modelo de conversación. |
| `VOSK_MODEL` | `models/voice/vosk-model-small-es-0.42` | ASR. |
| `VISION_CONFIDENCE` | `0.90` | Umbral de billetes. |
| `VISION_THREADS` | `2` | Hilos de ONNX. |

## Privacidad

Cámara, audio, texto, gastos y recordatorios se procesan en el equipo. Solo
clima y noticias consultan internet. Ollama y los modelos corren localmente. No
hay cuentas, analytics ni telemetría.
