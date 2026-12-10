# Acompaña — asistente local de baja visión

Aplicación web **100 % local** para identificar billetes colombianos con cámara
en vivo, oír la denominación, leer texto impreso, contar billetes y conversar en
español con un agente LFM. El navegador solo es la interfaz: la inferencia corre
en el mismo equipo, sin nube, Ollama ni contenedores en la inferencia. Docker es una opción de empaquetado local.

La experiencia es **manos libres primero**: una persona sin visión puede pulsar
un botón, hablar y oír. La pantalla existe para acompañantes, evaluación y
recuperación, y también se puede recorrer con teclado y lector de pantalla.

> **Alcance:** identifica denominaciones, no verifica autenticidad. Cuenta un
> billete por presentación, no montones ni pilas superpuestas.

## Índice

- [Qué hace](#qué-hace)
- [Arquitectura](#arquitectura)
- [Modelos](#modelos)
- [Arranque rápido](#arranque-rápido)
- [Uso](#uso)
- [Configuración](#configuración)
- [Verificación](#verificación)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Privacidad](#privacidad)
- [Embebido](#embebido)
- [Documentación](#documentación)
- [Limitaciones](#limitaciones)

## Qué hace

- **Visión en dos etapas:** un detector YOLO26n de una clase localiza las cajas
  y un clasificador de recortes decide entre **1.000, 2.000, 5.000, 10.000,
  20.000, 50.000 y 100.000 COP**. Ambos artefactos son obligatorios.
- **Anuncio con confianza combinada ≥ 0,90.** Si la caja mide menos de 120 px,
  si el clasificador duda entre 5.000 y 10.000/20.000, o si la confianza no
  alcanza, no se anuncia una denominación: se pide acercar el billete o mejorar
  la luz.
- **Confirmación temporal:** anuncia una denominación estable, no cada
  fotograma. Con varios billetes pide presentarlos de a uno.
- **Voz a texto** con Vosk español; **texto a voz** con Piper
  `es_MX-ald-medium`; **OCR** con Tesseract 5 sobre el frame actual, sin
  guardarlo en disco.
- **Manos libres con VAD:** filtro pasa-altos de 120 Hz, piso de ruido por
  percentil móvil, cierre de la orden por ~0,9 s de silencio o 6 s máximo. Cada
  orden empieza con **“Acompaña”**; el micrófono sigue escuchando, la orden se
  procesa al detectar silencio y la respuesta se dice en voz alta. Para otra
  orden volvés a decir “Acompaña”. La **cámara sigue en vivo** mientras hablás
  o el agente responde; la inferencia de visión baja a 3 FPS durante la escucha
  para no competir con el ASR.
- **Agente local LFM2.5-1.2B-Instruct** con rutas determinísticas para lo
  crítico: denominaciones, conteo, vueltas, gastos, recordatorios, alarmas,
  temporizadores, hora, navegación y ajustes. El LLM no puede inventar un
  resultado financiero.
- **Conteo de billetes** con total, desglose al terminar, deshacer y reinicio;
  se guarda en `data/ledger.json`. **B** activa el conteo y **Enter** suma el
  billete que está delante, incluso si es del mismo valor. Mientras contás, el
  anuncio dice solo la denominación y el total; el desglose por denominación
  aparece únicamente al terminar.
- **Contabilidad de bolsillo:** “cuánto llevo”, vueltos, gastos (“gasté 20 mil
  en taxi”) y consultas por día.
- **Recordatorios, alarmas y temporizadores** por hora absoluta, con lista,
  cancelación y cambio de hora; se guardan en `data/reminders.json`.
- **Un chat por llamada:** cada llamada al agente guarda pregunta, respuesta,
  acción, latencia, fuente y estado. Se puede continuar un chat de forma
  explícita; el historial se busca, repite, exporta y borra.
- **Cinco vistas accesibles:** Ahora, Chats, Métricas, Ajustes y Ayuda, con
  pestañas ARIA, foco gestionado, regiones vivas, atajos y guía hablada. La
  vista Ahora abre con un **dock de micrófono compacto** (orbe, estado, barra
  VAD y acciones) y la **cámara primero**; no hay tarjeta “Hablar” separada.
- **Métricas locales:** visión, agente, ASR, TTS, manos libres, interfaz,
  recursos, eventos crudos y exportación JSON/CSV.
- **Autodiagnóstico:** visión con tres muestras, TTS, Vosk, rutas del agente,
  chats, métricas, ajustes y recursos; muestra OK/FALLA y se puede ejecutar por
  voz.
- **Sin internet de verdad:** fuentes, estilos, scripts, modelos y datos son
  locales. No hay CDN ni analítica.

## Arquitectura

### Vista general

```text
┌──────────────────────────── Navegador (localhost) ────────────────────────────┐
│  Cámara ── JPEG/WebSocket ──┐        Micrófono ── PCM16/WebSocket ──┐          │
│  Teclado / lector ──────────┤                                      │          │
│  Vistas: Ahora · Chats · Métricas · Ajustes · Ayuda                │          │
└─────────────────────────────┬──────────────────────────────────────┬──────────┘
                              ▼                                      ▼
                     /ws/vision  ·  /api/vision                /ws/asr
                              │                                      │
                    ┌─────────┴─────────┐                          Vosk es
                    ▼                   ▼                            │
          Detector 1 clase      Clasificador 7 clases                │
          (cajas)               (recortes, 4 rotaciones)            │
                    └─────────┬─────────┘                          │
                              ▼                                      │
                    P(caja) × P(clase) ≥ umbral                     │
                              │                                      │
                              ▼                                      ▼
                    ┌─────────────────────────────────────────────────────┐
                    │  FastAPI · app/main.py                              │
                    │  /api/agent  /api/tts  /api/chats  /api/metrics      │
                    │  /api/settings  /api/ledger  /api/reminders          │
                    └───────┬──────────────────┬──────────────────┬───────┘
                            ▼                  ▼                  ▼
                    Rutas determinísticas   Chat + métricas    Piper TTS
                    (conteo, hora, ajustes)  data/*.json        /api/tts
                            │
                            ▼
                    llama.cpp + LFM2.5 (solo conversación abierta)
```

### Capas y responsabilidades

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Interfaz | `src/web/` | HTML/CSS/JS vanilla, cámara, micrófono, audio, vistas accesibles. |
| API | `app/main.py` | HTTP/WebSocket, ciclo de vida, watchdog del LLM, instrumentación y self-test. |
| Visión | `app/two_stage.py`, `app/box_detector.py`, `app/classifier.py`, `app/vision.py`, `app/temporal.py` | Detección, clasificación, recorte adaptativo, guardias y estabilidad temporal. |
| Voz | `app/voice.py` | Vosk (ASR) y Piper (TTS). |
| Texto | `app/ocr.py` | Tesseract sobre el último frame en memoria. |
| Agente | `app/agent.py`, `app/tools.py`, `app/spanish_numbers.py`, `app/spanish_time.py` | Rutas determinísticas, herramientas, números y horas en español, conversación LFM. |
| Estado | `app/ledger.py`, `app/chats.py`, `app/metrics.py`, `app/settings.py` | Conteo, gastos, recordatorios, chats, métricas y ajustes persistidos en JSON. |
| Diagnóstico | `app/diagnostics.py`, `app/selftest.py` | CPU, RAM, temperatura, disco, modelos y prueba cerrada. |
| Configuración | `app/config.py` | Rutas de modelos y datos, host, puerto, umbral y límites. |

### Flujo de visión

1. El navegador envía un JPEG por `/ws/vision` (o `/api/vision` para una foto).
2. El detector de una clase devuelve cajas normalizadas. Antes de inferir se
   añade un **borde del 3 %** para que un billete que llena el cuadro no quede
   cortado.
3. Cada caja se recorta con margen adaptativo: **0 %** si mide 160 px o más,
   **5 %** si es más pequeña.
4. El clasificador prueba las cuatro rotaciones y devuelve la probabilidad de
   cada denominación.
5. `P(caja) × P(clase)` decide: anuncio, candidato o silencio. La estabilidad
   temporal exige dos fotogramas consecutivos con la misma denominación.
6. Si el modo conteo está activo, `app/ledger.py` registra una presentación por
   billete y evita duplicados por fotograma.

### Flujo de una orden de voz

```text
Manos libres / Hablar / Espacio
        │
        ▼
Vosk o texto ──> /api/agent {text, source, chat_id?, view}
        │
        ├─ ruta determinística: billete, hora, recordatorio, conteo, ajuste,
        │  navegación, cálculo, gasto, autodiagnóstico…
        │   └─ hora: tool system_time → el LLM solo redacta el resultado
        └─ LLM solo si es conversación abierta
        │
        ▼
respuesta + acción + latencia + chat + métrica
        │
        ├─ data/chats.json (chat nuevo o continuación explícita)
        ├─ data/metrics.jsonl (evento de evaluación)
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
próxima palabra clave. Si la sala queda en silencio 7 s, se limpia
el reconocedor para no seguir traduciendo ruido. El TTS suena mientras el
micrófono sigue escuchando; el worklet deja de enviar audio mientras habla
Piper para no transcribir su propia voz.

### API principal

| Método | Ruta | Uso |
|---|---|---|
| `GET` | `/api/health` | Estado de los servicios, versión, umbral y chats. |
| `WS` | `/ws/vision` | Frames JPEG; devuelve cajas, clases, candidatos y conteo. |
| `POST` | `/api/vision` | Igual que el WebSocket, para una foto. |
| `WS` | `/ws/asr` | PCM16 16 kHz; parciales y finales. |
| `POST` | `/api/tts` | WAV de Piper. |
| `POST` | `/api/agent` | Orden + chat + acción + latencia. |
| `GET/POST/DELETE` | `/api/chats` | Listar, crear desde la UI y borrar todo. |
| `GET` | `/api/chats/{id}` | Chat completo. |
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

### Datos locales

| Archivo | Contenido | Se borra desde |
|---|---|---|
| `data/chats.json` | Llamadas, mensajes, acción, estado y metadatos. | Chats → Borrar todo / Ajustes. |
| `data/metrics.jsonl` | Eventos crudos para evaluación. | Métricas → Reiniciar. |
| `data/settings.json` | Umbral, fps, voz, contexto, tema y tamaño. | Ajustes. |
| `data/ledger.json` | Conteo actual y desglose. | Ajustes → Reiniciar conteo. |
| `data/reminders.json` | Recordatorios, alarmas y temporizadores. | Ajustes → Borrar recordatorios. |
| `data/expenses.json` | Gastos de hoy. | Ajustes → Borrar gastos. |

Nada de esto sale del equipo. La página no hace `fetch` a dominios externos.

### Interfaz

- **Ahora:** Manos libres, cámara, VAD (voz/ruido), conteo, última llamada y
  entrada de texto. Recibe el foco al empezar. `B` activa el conteo y `Enter`
  suma el billete que está delante.
- **Chats:** historial por llamada, búsqueda, detalle, continuación, repetición,
  reenvío de la pregunta, eliminación y exportación.
- **Métricas:** modelo, agente, voz, manos libres, interfaz, recursos, eventos y
  autodiagnóstico.
- **Ajustes:** umbral, fps, anuncios, voz de interfaz, bajo consumo, contexto,
  tema, tamaño de texto, pruebas y datos.
- **Ayuda:** guía, comandos, teclado, resolución de problemas y privacidad.

La navegación usa pestañas ARIA, flechas, `Home`, `End`, foco visible y regiones
`aria-live`. El detalle está en [`docs/accessibility.md`](docs/accessibility.md).

## Modelos

La app usa seis funciones locales: detección, clasificación, voz a texto,
texto a voz, OCR y conversación. El catálogo completo, con contratos,
preprocesado, métricas y licencias, está en
[`docs/models.md`](docs/models.md).

| Función | Modelo | Ruta | Entrada → salida |
|---|---|---|---|
| Detectar cajas | YOLO26n 1 clase `billete` | `models/vision/billetes_detector.onnx` | `[1,3,640,640]` → `[1,300,6]` |
| Clasificar | YOLO26n-cls 7 clases | `models/vision/billetes_classifier.onnx` | `[1,3,224,224]` → `[1,7]` |
| Voz a texto | Vosk español 0.42 | `models/voice/vosk-model-*/` | PCM16 16 kHz → texto |
| Texto a voz | Piper `es_MX-ald-medium` | `models/voice/vits-piper-es_MX-ald-medium/` | texto → WAV 22,05 kHz |
| OCR | Tesseract 5 `spa` | `models/ocr/spa.traineddata` | JPEG → texto |
| Conversación | LFM2.5-1.2B-Instruct Q4_0 | `models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf` | chat → texto |

### Visión en dos etapas

| Etapa | Artefacto | Métrica principal |
|---|---|---|
| Detector de cajas | `billetes_detector.onnx` | mAP50-95 **0,9552** en test; recall@0,90 **0,9373**; vertical **0,9272**. |
| Clasificador | `billetes_classifier.onnx` | Exactitud **0,9959** en test real; vertical **0,9975**; 20.000→5.000: 0/374. |

El detector de una clase sustituye al detector de siete clases porque localiza
mejor los billetes verticales, pequeños y rotados: recall@0,90 0,9373 frente a
0,7156 del detector antiguo en el mismo test. El clasificador recibe el recorte
y decide la denominación.

La app combina `P(caja) × P(clase)` y solo anuncia si supera **0,90**. Si la
caja mide menos de 120 px, o si el clasificador duda entre 5.000 y
10.000/20.000, pide acercar el billete. Antes de inferir se añade un borde del
3 % para los primeros planos; sin él, el ONNX bajaba a 0,54 en la muestra de
20.000 y con él sube a 0,98.

Prueba de extremo a extremo sobre 500 imágenes de test: 507/508 cajas localizadas,
exactitud de denominación 1,000, 486 cajas con confianza ≥ 0,90 y precisión
1,000 en ese umbral. A 0,25× de escala: recall de caja 0,875, denominación
1,000 y 62/104 anuncios ≥ 0,90, todos correctos. Latencia local: ~79–108 ms por
frame en CPU. El detalle está en `training/TEST_REPORT.md`.

### Voz, OCR y conversación

- **Vosk:** el modelo pequeño (`vosk-model-small-es-0.42`, 39 MB comprimido /
  58 MB en disco) es el valor por defecto; `scripts/run_mvp.sh` prefiere el
  grande (`vosk-model-es-0.42`, 1,4 GB comprimido / 2,3 GB en disco) si existe.
  Se puede forzar con `VOSK_MODEL`.
- **Piper:** `es_MX-ald-medium` sintetiza WAV mono a 22.050 Hz. El runtime
  cachea hasta 32 síntesis.
- **Tesseract:** usa `spa.traineddata` de `tessdata_fast`; si la confianza media
  es menor que 30 % o no hay palabras significativas, devuelve texto vacío para
  no inventar contenido.
- **LFM2.5:** `llama-server` escucha en `127.0.0.1:8080` con contexto 4096 y 6
  hilos. El LLM solo conversa y redacta resultados de herramientas; las rutas
  críticas son determinísticas y fallan cerradas.

Licencias: YOLO26n AGPL-3.0 (Ultralytics), Vosk Apache 2.0, Piper revisar
`MODEL_CARD` (runtime GPLv3), LFM Open License v1.0, Tesseract Apache 2.0,
llama.cpp MIT. El detalle y las fuentes están en
[`docs/models.md`](docs/models.md).

## Arranque rápido

Requisitos: Linux x86_64, `uv`, Python 3.11, CMake, compilador C++, FFmpeg,
Tesseract y cámara/micrófono compatibles con el navegador.

```bash
make install       # entorno Python y dependencias
make models        # descarga voz/OCR/LLM y copia los ONNX de visión
make build-llama   # compila llama-server, solo la primera vez
make run           # abre http://127.0.0.1:8010
```

Guía completa para instalar en otra PC, con dependencias por sistema y
solución de problemas: [`docs/setup.md`](docs/setup.md).

En Windows también podés usar Docker Desktop:

```bash
docker compose up --build
```

y abrir `http://localhost:8010`. La guía está en
[`docs/setup.md#9-windows-con-docker-desktop-alternativa`](docs/setup.md#9-windows-con-docker-desktop-alternativa).

`make run` deja la app en primer plano. Para que quede corriendo y se reinicie
sola, usá los servicios de usuario de `deploy/systemd-user/README.md`:

```bash
cp deploy/systemd-user/*.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now acompania-llama.service acompania-app.service
```

En Ubuntu, Tesseract y el idioma español se instalan con
`tesseract-ocr tesseract-ocr-spa`. `make models` deja además
`models/ocr/spa.traineddata`.

Abrí **http://127.0.0.1:8010** y permití cámara y micrófono. `getUserMedia`
exige localhost o HTTPS; no usar la IP LAN sin HTTPS.

Para priorizar precisión de voz:

```bash
make models-large   # descarga vosk-model-es-0.42 (1,4 GB, ~7,5 % WER)
```

El modelo grande necesita ~2–4 GB de RAM adicionales.

## Uso

1. **Iniciar cámara** y acercar un solo billete.
2. Las cajas muestran denominación y porcentaje cuando superan 90 %.
3. **Hablar** o **Espacio** inicia/termina la escucha; la transcripción pasa al
   agente.
4. **Manos libres** mantiene el micrófono escuchando; decí **“Acompaña”** y
   luego la orden.
5. **Leer texto** ejecuta OCR sobre el frame actual.
6. **Repetir** reproduce la última locución; **Detener** la interrumpe.
7. **Conteo** acumula un billete por presentación; **Deshacer** quita el último
   y **Reiniciar** deja el total en cero.
8. La entrada de texto permite conversar sin micrófono.
9. **Chats** guarda cada llamada por separado. “Continuar este chat” añade la
   siguiente llamada al mismo hilo; “Nuevo chat” vuelve al modo de un chat por
   llamada.
10. **Métricas** resume el sistema y permite autodiagnóstico y exportación.
11. **Ajustes** aplica los cambios al momento.
12. **Ayuda** contiene la guía, las órdenes y la resolución de problemas.

La primera vez aparece una guía hablada de 6 pasos; se puede repetir desde
**Guía rápida**, **Ajustes** o **Ayuda**.

Comandos de ejemplo:

- “¿Qué billete tengo en la mano?” · “¿Este billete es de veinte mil pesos?”
- “Empieza a contar” · “¿Cuánto llevo?” · “Deshaz el último” · “Termina de contar”.
- “Pagué con cincuenta mil y vale treinta y dos mil” · “¿Cuánto es 20 mil por 3?” · “El 10 por ciento de 50 mil”.
- “Gasté 20 mil en taxi” · “¿Cuánto he gastado hoy?” · “¿En qué he gastado?”.
- “Recuérdame mañana a las cuatro y media de la mañana tomar agua”.
- “Pon una alarma a las cinco de la tarde” · “Programa un temporizador de diez minutos”.
- “¿Qué recordatorios tengo?” · “Cambia el recordatorio de tomar agua a las cinco”.
- “¿Qué hora es?” · “¿Qué día es hoy?” · “¿Cuánto falta para las cinco?”.
- “Lee el documento” · “Repite” · “Detén el audio” · “Ayuda”.
- “Abre los chats” · “Abre las métricas” · “Abre los ajustes” · “Abre la guía”.
- “Lee la pantalla” · “Estado del sistema” · “Autodiagnóstico”.
- “Sube el umbral” · “Pon el umbral en 95” · “Desactiva los anuncios”.
- “Aumenta el texto” · “Texto normal” · “Tema claro” · “Modo oscuro”.

## Configuración

Los ajustes se guardan en `data/settings.json` y se validan en el servidor:

| Ajuste | Valores | Efecto |
|---|---|---|
| `confidence_threshold` | 0,50–0,995 | Umbral de anuncio de visión. |
| `candidate_threshold` | menor que el umbral | Zona de “acércate”. |
| `camera_fps` | 2, 4, 6 u 8 | Frecuencia de la cámara. |
| `announce_detections` | sí/no | Anuncios automáticos de billetes. |
| `interface_voice` | sí/no | Voz de la interfaz. |
| `context_mode` | `off`, `last`, `chat` | Contexto entre llamadas. |
| `low_power` | sí/no | Baja la cámara a 2 fps. |
| `theme` | `dark`, `light`, `auto` | Tema visual. |
| `text_scale` | 1,0 / 1,15 / 1,3 | Tamaño del texto. |

Variables de entorno útiles: `ACOMPANA_HOST`, `ACOMPANA_PORT`,
`ACOMPANA_DATA`, `VOSK_MODEL`, `VISION_CONFIDENCE`, `VISION_THREADS` y
`LLM_BASE_URL`.

## Verificación

```bash
make test    # 121 pruebas: números, horas, visión real, dos etapas, OCR,
             # conteo, gastos, chats, métricas, ajustes, web, API, ASR y TTS
make smoke   # además: Piper -> Vosk conserva "veinte mil pesos"
```

Además de las pruebas:

- Autodiagnóstico en la app (`GET /api/self-test`): visión 20.000/10.000/dos
  billetes, TTS, Vosk, rutas del agente, chats, métricas, ajustes y recursos.
- Prueba de navegador real (Brave) con las cinco vistas, guía, chats, ajustes,
  métricas, exportaciones y manos libres con micrófono de prueba.
- Lighthouse de accesibilidad sobre la página local.
- Prueba de visión por API con las muestras de `assets/samples/`.
- VAD con micrófono falso: detección voz/ruido, cierre por silencio y TTS
  mientras Manos libres sigue escuchando.
- Conteo con `B` + `Enter`: dos billetes iguales de 20.000 suman 40.000.

Las pruebas usan `ACOMPANA_DATA` en un directorio temporal, así que nunca tocan
los chats, el conteo ni las métricas del usuario. Las cifras medidas en este PC
no se presentan como benchmarks de la Orange Pi.

## Estructura del repositorio

```text
app/                 API, visión, voz, agente, chats, métricas y ajustes
src/web/             index.html, styles.css, app.js, audio-worklet.js,
                     manifest.webmanifest, service-worker.js, fonts/
tests/               121 pruebas unitarias e integración
docs/                arquitectura, modelos, accesibilidad, métricas, embebido
docs/history/        material histórico: placa, optimización y detector retirado
docs/qa-results/     capturas, self-test y reportes de control de calidad
deploy/              systemd + kiosco Brave
training/            carriles Kaggle, reportes y scripts de verificación
assets/samples/      billetes reales para smoke tests
scripts/             arranque, descarga de modelos, compilación de llama.cpp
Dockerfile           imagen opcional para Docker Desktop
docker-compose.yml   un solo contenedor con la app y llama.cpp
models/              artefactos locales (ignorado por git)
vendor/              llama.cpp y dependencias (ignorado por git)
data/                chats, métricas, ajustes, conteo, recordatorios y gastos
logs/                salida de la app y de llama-server (ignorado por git)
```

## Privacidad

- `data/chats.json`: historial de llamadas; cada llamada es un chat.
- `data/metrics.jsonl`: eventos de evaluación sin audio ni imagen.
- `data/settings.json`: umbral, fps, voz, contexto, tema y tamaño.
- `data/ledger.json`, `data/reminders.json`, `data/expenses.json`: conteo,
  recordatorios y gastos.

No hay cuentas, nube, analítica ni peticiones a dominios externos. Todo se borra
desde Chats, Métricas o Ajustes. El service worker solo cachea el shell de la
interfaz; nunca cachea `/api` ni WebSockets.

## Embebido

La guía para Orange Pi/Raspberry Pi, unidades systemd, modo quiosco y la
advertencia de micrófono/HTTPS está en
[`docs/embedded.md`](docs/embedded.md). La plantilla ejecutable vive en
`deploy/`.

## Documentación

- [`docs/setup.md`](docs/setup.md): instalación desde cero en otra PC y guía de
  comandos.
- [`docs/architecture.md`](docs/architecture.md): capas, módulos, API, datos y
  flujos.
- [`docs/models.md`](docs/models.md): contratos, métricas y licencias de los
  modelos.
- [`docs/accessibility.md`](docs/accessibility.md): diseño para baja visión.
- [`docs/metrics.md`](docs/metrics.md): evaluación y exportación.
- [`docs/embedded.md`](docs/embedded.md): despliegue en placa.
- [`docs/README.md`](docs/README.md): índice completo de la documentación.
- [`training/TEST_REPORT.md`](training/TEST_REPORT.md): métricas finales de
  visión y distancia.
- [`training/RESEARCH.md`](training/RESEARCH.md): referencia académica y
  decisiones de diseño.

## Limitaciones

- No verifica autenticidad ni detecta billetes falsos.
- No cuenta montones ni billetes superpuestos de forma confiable.
- Una caja pequeña, borrosa o ambigua produce una petición de acercarse, no una
  denominación.
- El OCR depende de la luz y del enfoque; puede devolver texto vacío antes que
  inventar contenido.
- Las métricas de latencia se midieron en el PC de desarrollo; hay que
  repetirlas en el equipo final.
