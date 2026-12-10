# Arquitectura de Acompaña

Acompaña es una aplicación **local-first** para una persona con baja visión. La
interfaz no es un panel de administración: es una consola de voz con una página
web que también funciona con teclado y lector de pantalla. La inferencia ocurre
en el mismo equipo; el navegador solo captura cámara/micrófono, reproduce audio
y presenta estados.

## Principios

1. **La voz manda.** El camino principal es pulsar Manos libres, hablar y oír.
   La pantalla existe para acompañantes, evaluación y recuperación.
2. **Lo crítico no pasa por el LLM.** Denominaciones, conteo, recordatorios,
   alarmas, temporizadores, hora, vueltos, gastos y navegación tienen rutas
   determinísticas. El LLM conversa y, si falla, la app falla cerrada.
3. **Cada llamada es un chat.** Una llamada al agente crea un chat con la
   pregunta, la respuesta, la acción, la latencia y el estado. Se puede
   continuar un chat de forma explícita, pero nada se mezcla en silencio.
4. **Todo se puede evaluar.** Visión, agente, escucha, voz, interfaz y manos
   libres escriben métricas locales; el autodiagnóstico comprueba el sistema.
5. **Sin internet.** Fuentes, estilos, scripts, modelos y datos son locales. No
   hay CDN, analítica, nube ni contenedores en la inferencia.

## Capas

```text
┌──────────────────────────────────────────────────────────────┐
│ Navegador (Brave/Chromium, localhost)                        │
│  cámara ── JPEG/WebSocket ─┐                                 │
│  micrófono ─ PCM16/WebSocket ─┐                              │
│  UI accesible: Ahora, Chats, Métricas, Ajustes, Ayuda        │
└──────────────────────────────┬───────────────────────────────┘
                               │ HTTP/WebSocket loopback
┌──────────────────────────────▼───────────────────────────────┐
│ FastAPI (app/main.py)                                        │
│  /api/vision, /ws/vision   /ws/asr   /api/tts   /api/agent   │
│  /api/chats  /api/metrics  /api/settings  /api/self-test      │
│  /api/diagnostics  /api/ledger  /api/reminders  /api/expenses│
└───────┬───────────────┬───────────────┬───────────────┬──────┘
        │               │               │               │
   ONNX Runtime     Vosk + Piper    Tesseract      llama.cpp/LFM
   detector+clf     ASR/TTS         OCR            conversación
        │               │               │               │
        └───────────────┴────── data/ ┴───────────────┘
             chats.json, metrics.jsonl, settings.json,
             ledger.json, reminders.json, expenses.json
```

## Módulos

| Archivo | Responsabilidad |
|---|---|
| `app/main.py` | API HTTP/WebSocket, ciclo de vida, watchdog del LLM, instrumentación y self-test. |
| `app/two_stage.py` | Detector de cajas + clasificador, recorte adaptativo y guardias. |
| `app/box_detector.py` | Detector YOLO26n de una clase con borde del 3 %. |
| `app/classifier.py` | Preprocesado del recorte, cuatro rotaciones y softmax de 7 clases. |
| `app/vision.py` | Error compartido y contrato básico de visión. |
| `app/voice.py` | Vosk (ASR) y Piper (TTS). |
| `app/ocr.py` | Tesseract sobre el frame actual. |
| `app/agent.py` | Rutas determinísticas + conversación LFM + redacción de la hora con el resultado de la herramienta. |
| `app/tools.py` | Herramienta `system_time`: reloj y zona horaria del servidor. |
| `app/spanish_numbers.py` | Cardinales, montos, denominaciones y validación de frases. |
| `app/spanish_time.py` | Horas, fechas, “mañana”, duraciones y horas absolutas. |
| `app/ledger.py` | Conteo, recordatorios, alarmas y gastos persistentes. |
| `app/chats.py` | Un chat por llamada, continuación explícita, búsqueda y exportación. |
| `app/metrics.py` | JSONL de eventos + resumen, percentiles y exportación. |
| `app/settings.py` | Ajustes validados y persistidos (umbral, fps, voz, tema). |
| `app/diagnostics.py` | CPU, RAM, temperatura, disco, modelos y datos. |
| `app/selftest.py` | Prueba cerrada de visión, voz, escucha, agente y stores. |
| `app/config.py` | Rutas de modelos, datos, host, puerto, umbral y límites. |
| `src/web/` | Interfaz vanilla, sin dependencias externas. |

## Flujo de una llamada

```text
Manos libres / Hablar / Escribir
        │
        ▼
Vosk o texto ──> /api/agent {text, source, chat_id?, view}
        │
        ├─ ruta determinística (billete, hora, recordatorio, conteo, ajuste…)
        │   └─ hora: herramienta system_time → LLM redacta el resultado
        └─ LLM solo si es conversación abierta
        │
        ▼
respuesta + acción + latencia
        │
        ├─ chat nuevo o continuación (data/chats.json)
        ├─ evento de métricas (data/metrics.jsonl)
        ├─ Piper /api/tts (si hay algo que decir)
        └─ la UI ejecuta la acción: abrir vista, cámara, manos libres…
```

La confianza de visión es `P(caja) × P(clase)`. El anuncio solo ocurre si
supera el umbral configurado (90 % por defecto). Las cajas menores de 120 px o
la ambigüedad 5.000/10.000/20.000 se convierten en “acércate”.

La voz pasa por un filtro pasa-altos de 120 Hz y un VAD de energía con piso de
ruido por percentil móvil. Cada orden empieza con “Acompaña”. La orden se cierra
a los ~0,9 s de silencio, a los 6 s de audio o al pulsar el botón. Al terminar,
el micrófono sigue escuchando, el agente responde y queda a la espera de la
próxima palabra clave. La cámara no se pausa al escuchar: el video sigue en
vivo y la inferencia de visión baja a 3 FPS mientras el ASR está activo. Si la
sala queda en silencio 7 s, se limpia
el reconocedor para no seguir traduciendo ruido. El TTS suena mientras el
micrófono sigue escuchando; el worklet deja de enviar audio mientras habla
Piper para no transcribir su propia voz. En modo conteo, las frases claras de
terminar se resuelven con reglas y las variantes ambiguas pasan por el
clasificador local del LLM; el desglose por denominación se reserva para el
cierre.

## Modelos

La app carga seis capacidades locales, cada una con su propio artefacto:
detección de cajas, clasificación de denominación, ASR, TTS, OCR y LLM. El
detalle de contratos, métricas y licencias está en [`models.md`](models.md).

La configuración de rutas y límites vive en `app/config.py` y se puede ajustar
con variables de entorno:

| Variable | Valor por defecto | Efecto |
|---|---|---|
| `ACOMPANA_HOST` / `ACOMPANA_PORT` | `127.0.0.1` / `8010` | Dirección de la API. |
| `ACOMPANA_DATA` | `data/` | Directorio de chats, métricas y ajustes. |
| `VOSK_MODEL` | modelo pequeño | Ruta a un modelo Vosk alternativo. |
| `VISION_CONFIDENCE` | `0.90` | Umbral inicial de anuncio. |
| `VISION_THREADS` | `2` | Hilos de ONNX Runtime. |
| `LLM_BASE_URL` | `http://127.0.0.1:8080/v1` | Servidor llama.cpp. |

## Datos locales

| Archivo | Contenido | Se puede borrar desde |
|---|---|---|
| `data/chats.json` | Llamadas, mensajes, acción, estado y metadatos. | Chats → Borrar todo / Ajustes. |
| `data/metrics.jsonl` | Eventos crudos para evaluación. | Métricas → Reiniciar. |
| `data/settings.json` | Umbral, fps, voz, contexto, tema y tamaño. | Ajustes. |
| `data/ledger.json` | Conteo actual. | Ajustes → Reiniciar conteo. |
| `data/reminders.json` | Recordatorios, alarmas y temporizadores. | Ajustes → Borrar recordatorios. |
| `data/expenses.json` | Gastos de hoy. | Ajustes → Borrar gastos. |

Nada de esto sale del equipo. La página no usa `fetch` a dominios externos.

## API principal

| Método | Ruta | Uso |
|---|---|---|
| `GET` | `/api/health` | Estado de los 5 servicios, versión, umbral y chats. |
| `WS` | `/ws/vision` | Frames JPEG; devuelve cajas, clases, candidatos y conteo. |
| `POST` | `/api/vision` | Igual que el WebSocket, para una foto. |
| `WS` | `/ws/asr` | PCM16 16 kHz; parciales y finales. |
| `POST` | `/api/tts` | WAV de Piper. |
| `POST` | `/api/agent` | Orden + chat + acción + latencia. |
| `GET/POST/DELETE` | `/api/chats` | Listar, crear desde la UI, borrar todo. |
| `GET` | `/api/chats/{id}` | Chat completo. |
| `DELETE` | `/api/chats/{id}` | Borrar un chat. |
| `GET` | `/api/chats/export` | Markdown, JSON o CSV. |
| `GET` | `/api/metrics` | Resumen y eventos recientes. |
| `POST` | `/api/metrics/event` | Evento de interfaz. |
| `GET` | `/api/metrics/export` | JSON o CSV. |
| `POST` | `/api/metrics/reset` | Reiniciar evaluación. |
| `GET/PUT` | `/api/settings` | Leer y validar ajustes. |
| `GET` | `/api/diagnostics` | Recursos y modelos. |
| `GET` | `/api/self-test` | Autodiagnóstico cerrado. |
| `GET` | `/api/ledger` | Estado del conteo. |
| `POST` | `/api/ledger/{start,stop,undo,reset,count}` | Controlar el conteo. |
| `GET` | `/api/reminders` | Recordatorios pendientes. |
| `GET` | `/api/reminders/due` | Recordatorios vencidos. |
| `DELETE` | `/api/reminders` | Borrar todos los recordatorios. |
| `GET` | `/api/expenses` | Gastos de hoy. |
| `DELETE` | `/api/expenses` | Borrar los gastos. |

## Interfaz

- **Ahora**: botón Manos libres, cámara, voz con VAD (voz/ruido), conteo,
  última llamada y entrada de texto. Es la vista principal y la que recibe el
  foco al empezar. `B` activa el conteo y `Enter` suma el billete que está
  delante, incluso si es del mismo valor.
- **Chats**: historial separado por llamada, búsqueda, detalle, continuación,
  repetición, reenviar la pregunta, eliminar y exportar.
- **Métricas**: resumen, modelo, agente, manos libres, interfaz, recursos y
  eventos recientes. Autodiagnóstico y exportación.
- **Ajustes**: umbral, fps, anuncios, voz de interfaz, bajo consumo, contexto,
  tema, tamaño de texto, pruebas y datos.
- **Ayuda**: guía, comandos, teclado, resolución de problemas y privacidad.

La navegación es por pestañas ARIA, con flechas, `Home`, `End`, foco visible y
anuncios por regiones `aria-live`. El detalle completo está en
[`accessibility.md`](accessibility.md).

`src/web/app.js` se mantiene como un único archivo vanilla, sin build step, para
que el quiosco embebido no dependa de Node ni de un bundler. Está dividido en
secciones comentadas (utilidades, salud, cámara, visión, voz, agente, chats,
métricas, ajustes, onboarding y eventos) y se sirve con versión en la URL.

## Despliegue

La app está pensada para un quiosco local en `127.0.0.1`. Para un equipo
embebido, los servicios, el modo quiosco y las consideraciones de micrófono y
HTTPS están en [`embedded.md`](embedded.md). La evaluación de métricas está en
[`metrics.md`](metrics.md).
