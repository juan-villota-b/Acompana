# Métricas y evaluación

La pantalla **Métricas** y el endpoint `/api/metrics` existen para responder
preguntas concretas de evaluación, no para llenar un tablero. Cada evento se
guarda como una línea JSON en `data/metrics.jsonl`; el resumen se calcula en
memoria y se puede exportar a JSON o CSV.

## Qué se mide

### Modelo de visión

| Métrica | Origen | Para qué sirve |
|---|---|---|
| Detector y clasificador | Ficha de entrenamiento | Identificar la versión evaluada. |
| mAP50-95 = 0,9552 | Test del detector | Calidad de localización. |
| Exactitud 0,9959 / vertical 0,9975 | Test del clasificador | Calidad de denominación. |
| Umbral actual | `data/settings.json` | Reproducir la decisión de anuncio. |
| Muestras de visión | Eventos `vision` | Volumen real analizado. |
| Anuncios ≥ umbral | `status=single` | Cuántas veces se dio una denominación. |
| Candidatos | `candidates` | Cuántas veces se pidió acercarse. |
| Latencia p50/p95 | `inference_ms` | Coste por frame en el equipo real. |
| Confianza media/p95 | `confidence` | Margen real de las decisiones. |
| Denominaciones | `denomination` | Distribución de lo que ve la cámara. |

La confianza que se anuncia es `P(caja) × P(clase)`. El clasificador se evalúa
con cuatro rotaciones y el recorte adaptativo; la ficha completa está en
`training/TEST_REPORT.md`.

### Asistente

| Métrica | Origen | Para qué sirve |
|---|---|---|
| Llamadas | Eventos `agent` | Volumen de uso. |
| Latencia p50/p95 | `latency_ms` | Tiempo percibido por la persona. |
| Acciones | `action` | Qué herramientas se usan de verdad. |
| Fuentes | `source` (`text`, `voice`, `hands_free`, `quick`) | Cuánto del producto pasa por voz. |
| Correctas / fallback | `ok`, `fallback` | Salud del asistente y de las rutas. |
| Herramienta | `tool=system_time` | La hora se consultó al reloj del sistema. |
| Chats | `data/chats.json` | Trazabilidad de cada llamada. |

Cada llamada crea un chat con `latency_ms`, `action`, `source`, `status`,
`threshold`, `view` y, si aplica, denominación y confianza. El chat se puede
exportar a CSV para analizarlo con pandas/Excel.

### Manos libres y voz

| Métrica | Origen | Para qué sirve |
|---|---|---|
| Activaciones | `ui:hands_free_start` | Cuántas veces se usó el modo principal. |
| Desactivaciones | `ui:hands_free_stop` | Duración de la sesión. |
| Inicios de escucha | `ui:voice_start` | Aperturas de micrófono. |
| Finales de voz | `ui:voice_final` | Comandos que llegaron al asistente. |
| Procedimiento | `wake`, `direct`, `manual`, `socket-close` | Cómo se cerró la orden. |
| Latencia final | `asr_final.p50/p95` | Del último audio al texto final. |
| Duración de escucha | `asr.avg_ms` | Cuánto tarda una sesión. |
| Síntesis | `tts.p50/p95` | Coste de Piper. |
| VAD · inicio de voz | `ui:vad_speech_start` | Cuántas veces se detectó voz sobre el ruido. |
| VAD · fin de orden | `ui:vad_end` (`silence`, `max`, `no-speech`) | Por qué se cerró la orden y cuánto duró. |
| VAD · limpieza de silencio | `ui:vad_silence_reset` | Veces que se limpió Vosk por una sala silenciosa. |
| Voz ignorada | `ui:voice_ignored` | Frases sin “Acompaña” que no se enviaron al asistente. |
| Errores | `voice_error`, `camera_error` | Puntos de fricción. |

### Interfaz

| Métrica | Origen | Para qué sirve |
|---|---|---|
| Vistas abiertas | `ui:view_open` | Qué pantallas se usan. |
| Guía iniciada/terminada | `ui:onboarding_start/done` | Si la primera vez funciona. |
| Chats abiertos | `ui:chat_open` | Si el historial se consulta. |
| Ajustes cambiados | `ui:settings_change` | Qué configuración se toca. |
| Pruebas | `ui:mic_test`, `speaker_test`, `camera_error` | Salud del equipo. |
| Autodiagnósticos | `self_test` | Verificaciones cerradas. |
| Exportaciones | `ui:export` | Uso de los datos para evaluación. |
| Conteo manual | `ui:count_manual` | Frecuencia del botón “Contar este”. |

## Formato de evento

```json
{"ts": 1765323000.12, "event": "agent", "ms": 18.4, "action": "time",
 "source": "hands_free", "fallback": false, "ok": true, "chat_id": "a1b2c3d4e5f6",
 "text_len": 18, "response_len": 31, "view": "now"}
```

```json
{"ts": 1765323001.03, "event": "vision", "ms": 79.2, "status": "single",
 "detections": 1, "candidates": 0, "denomination": 20000,
 "confidence": 0.98456, "box_px": 640.0, "threshold": 0.9, "persistent": false}
```

```json
{"ts": 1765323002.44, "event": "asr", "ms": 2262.0, "final_ms": 471.7,
 "partials": 5, "chars": 18, "hands_free": true, "ok": true}
```

```json
{"ts": 1765323003.10, "event": "ui", "name": "vad_end",
 "reason": "silence", "ms": 2100, "hands_free": true}
```

## Cómo leer el resumen

- `totals.agent_calls`: llamadas al asistente desde el último reinicio.
- `agent.p50_ms` / `p95_ms`: percentiles de latencia; p95 es el caso lento que
  percibe la persona.
- `agent.sources.hands_free`: proporción del producto que realmente es manos
  libres.
- `agent.actions`: si las rutas críticas se usan; `none` indica conversación
  abierta.
- `vision.statuses.single`: anuncios; `empty`/`multiple` muestran fricción.
- `vision.candidates_total`: veces que se pidió acercarse.
- `asr_final.p95_ms`: retardo del último audio al texto.
- `ui.onboarding_done / onboarding_start`: tasa de finalización de la guía.

## Autodiagnóstico

`GET /api/self-test` ejecuta, sin tocar datos del usuario:

1. Visión con `20000.jpg` → 20.000.
2. Visión con `10000.jpg` → 10.000.
3. Visión con `dos-billetes.jpg` → 5.000 y 100.000.
4. TTS: WAV válido.
5. Vosk: recognizer listo.
6. Asistente: rutas de hora y suma.
7. Chats: crear, leer y borrar un chat temporal.
8. Métricas: escribir un evento.
9. Ajustes: umbral y fps.
10. Diagnóstico: CPU/RAM.

La UI muestra cada comprobación con OK/FALLA, detalle y milisegundos. Si algo
falla, el resultado se anuncia por voz y se guarda como evento `self_test`.

## Exportar

- `GET /api/chats/export?format=md|json|csv`
- `GET /api/metrics/export?format=json|csv`

El CSV de chats incluye `id`, fecha, fuente, acción, estado, título, pregunta,
respuesta, latencia, confianza y denominación. El JSON de métricas incluye el
resumen y todos los eventos crudos.

## Protocolo de evaluación sugerido

1. **Antes de la sesión**: ejecutar el autodiagnóstico; exigir 10/10.
2. **Modelo**: probar 20.000, 10.000 y dos billetes a 30 cm, 50 cm y 1 m;
   registrar denominación, confianza y si pidió acercarse.
3. **Manos libres**: 20 órdenes reales (hora, billete, conteo, recordatorio,
   lectura, navegación, ajuste). Medir:
   - activación → primer parcial;
   - fin de habla → texto final (`asr_final`);
   - texto final → respuesta (`agent.latency_ms`);
   - respuesta → audio (`tts`);
   - aciertos/errores.
4. **Interfaz**: recorrer las 5 vistas con teclado y lector; completar la guía;
   cambiar umbral, tema y tamaño; exportar chats y métricas.
5. **Estrés**: luz baja, billete inclinado, dos billetes, ruido de fondo,
   micrófono bloqueado, cámara ocupada.
6. **Cierre**: exportar CSV/JSON y comparar con la línea base.

## Privacidad

Las métricas no incluyen audio, imagen ni texto completo: guardan longitudes,
acciones, denominaciones, confidencias y latencias. Los chats sí guardan el
texto de la llamada porque son el historial del usuario; se pueden borrar desde
Chats o Ajustes. Todo queda en `data/` y no se envía a ningún servidor externo.

## Reinicio

- `POST /api/metrics/reset` borra `metrics.jsonl` y reinicia contadores.
- `DELETE /api/chats` borra el historial de chats.
- El autodiagnóstico no borra chats del usuario: crea y elimina su propio chat
  temporal con fuente `self_test`.
