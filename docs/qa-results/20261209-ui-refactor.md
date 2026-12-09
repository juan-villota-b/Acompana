# QA · refactor de interfaz y evaluación · 2026-12-09

Equipo: PC de desarrollo, Ubuntu, Brave 158.1.100.62, app `0.2.0`.
Modelos activos: YOLO26n de una clase + clasificador, Vosk large español,
Piper `es_MX-ald-medium`, Tesseract 5 `spa`, LFM2.5-1.2B Q4_0 con llama.cpp.

Capturas:

- [`desktop-ahora.png`](20261209/desktop-ahora.png)
- [`desktop-guia.png`](20261209/desktop-guia.png)
- [`desktop-chats.png`](20261209/desktop-chats.png)
- [`desktop-metricas.png`](20261209/desktop-metricas.png)
- [`desktop-ajustes.png`](20261209/desktop-ajustes.png)
- [`desktop-ayuda.png`](20261209/desktop-ayuda.png)
- [`movil-ahora.png`](20261209/movil-ahora.png)
- [`movil-chat.png`](20261209/movil-chat.png)
- [`movil-ajustes.png`](20261209/movil-ajustes.png)

Datos crudos: [`self-test.json`](20261209/self-test.json), [`health.json`](20261209/health.json),
[`metrics-snapshot.json`](20261209/metrics-snapshot.json).

VAD, salida de voz y conteo manual: [`20261209-vad-count.md`](20261209-vad-count.md).

## Resultado

| Prueba | Resultado |
|---|---|
| `make test` | **117 passed** |
| `GET /api/self-test` | **10/10 OK**, 281,6 ms |
| Visión 20.000 | 0,98456 · single |
| Visión 10.000 | 0,97594 · single |
| Dos billetes | 5.000 0,9109 + 100.000 0,90292 · multiple |
| Lighthouse Ahora | Accesibilidad **100**, Best Practices **100**, SEO **100** |
| Lighthouse Chats | 100 / 100 / 100 |
| Lighthouse Métricas | 100 / 100 / 100 |
| Lighthouse Ajustes | 100 / 100 / 100 |
| Lighthouse Ayuda | 100 / 100 / 100 |
| Escritorio 1000×700 | 5 modelos en una fila, sin overflow |
| Móvil 390×844 | `scrollWidth == innerWidth` (overflow 0), rail fijo, tabs 70,8×52,8 px, orbe 210 px |
| Chat móvil | lista oculta al abrir detalle, “Volver” visible, sin overflow |
| Ajustes móvil | 19 controles, umbral 90 %, sin overflow |
| Recursos externos | 0 peticiones fuera de `127.0.0.1:8010` |
| Errores de consola | 0 tras la carga final |
| Exportación | chats MD/JSON/CSV y métricas JSON/CSV verificadas |

## Manos libres con micrófono de prueba

Se lanzó una instancia Brave aparte con `--use-fake-ui-for-media-stream`,
`--use-fake-device-for-media-stream` y un WAV Piper→16 kHz con la frase
“Acompaña, ¿qué hora es?”. El flujo completo:

- El botón pasó a `aria-pressed=true`, etiqueta “Escuchando”.
- Vosk produjo parciales y cerró la orden.
- Se creó un chat con `source=hands_free`, `action=time`, `status=ok`.
- El agente respondió “Son las dos y treinta y uno de la mañana”.
- Métricas: `asr_final.p50 = 471,7 ms`, `agent.sources.hands_free = 5`,
  `ui.hands_free_start = 2`, `voice_final = 2`.
- Al pulsar de nuevo, `aria-pressed=false` y estado “Entendido.”.

El perfil de Brave controlado por el MCP tenía el micrófono **denegado** para
`127.0.0.1`; la app mostró correctamente el aviso de permiso bloqueado. La
prueba con micrófono de prueba confirma el camino completo cuando el permiso
está concedido. En el Brave del usuario hay que abrir el candado de la barra de
direcciones y permitir micrófono/cámara.

## Cámara y foto

Con la cámara falsa de Brave se verificó:

- `getUserMedia` abre video 1280×720, `readyState=4`.
- El WebSocket de visión conecta y el estado pasa a “No veo billetes”.
- No aparece el bloque de error.
- Subir `assets/samples/20000.jpg` muestra “En la foto veo 20.000 COP”,
  badge “Foto” y overlay de 640 px.

## Cobertura funcional del refactor

- Cinco vistas con pestañas ARIA, foco al `h1`, scroll al inicio y sin overflow.
- Guía hablada de 6 pasos, con prueba de micrófono/voz/cámara y cierre que
  devuelve el foco a Manos libres.
- Un chat por llamada; continuación explícita; búsqueda; detalle con pregunta,
  respuesta, acción, fuente, estado y latencia; repetir, reenviar, eliminar y
  exportar.
- Métricas de modelo, agente, ASR, TTS, manos libres, interfaz, recursos,
  eventos y autodiagnóstico.
- Ajustes de umbral, fps, anuncios, voz de interfaz, bajo consumo, contexto,
  tema y tamaño; guardado en servidor y aplicación inmediata.
- Navegación y ajustes por voz: “abre los chats”, “lee la pantalla”, “estado del
  sistema”, “autodiagnóstico”, “pon el umbral en 90”.
- Service worker y manifest; todos los recursos son locales.
- `docs/architecture.md`, `docs/accessibility.md`, `docs/metrics.md`,
  `docs/embedded.md` y `deploy/` añadidos.

## Observaciones

1. El 100.000 sigue cerca del umbral (0,90292); en algunos frames puede pedir
   acercarse. Es el comportamiento conservador esperado.
2. El micrófono exige `localhost`, `127.0.0.1` o HTTPS. Para un quiosco, abrir
   siempre `127.0.0.1`; para un teléfono en LAN, usar túnel SSH o HTTPS con CA
   de confianza.
3. Vosk puede confundir la palabra de activación en ruido; la ventana de 15 s y
   las órdenes directas mitigan el problema. En la prueba con audio sintético
   apareció un falso positivo (“ah”) al repetir el WAV en bucle; no ocurre con
   una locución normal.
4. Las métricas y chats de esta sesión son de prueba. Antes de entregar, se
   pueden borrar desde Chats/Métricas o con `DELETE /api/chats` y
   `POST /api/metrics/reset`.
