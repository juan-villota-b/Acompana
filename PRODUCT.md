# Producto

<!-- impeccable:product-schema 1 -->

> Las claves de sección se conservan en inglés porque las lee la herramienta de
> diseño Impeccable. El contenido está en español y describe el producto actual.
> La documentación técnica vive en [`docs/`](docs/).

## Platform

web

## Stack

Python/FastAPI, ONNX Runtime, Vosk, Piper, Ollama y HTML/CSS/JS vanilla. Todo escucha en localhost; sin contenedores en la inferencia, CDN, analítica ni
inferencia alojada.

## Users

Personas con baja visión que necesitan identificar un billete colombiano por
vez, contar efectivo, llevar su billetera y usar un asistente de voz sin mirar
una pantalla. El
primer evaluador es Juan David con la cámara, el micrófono y los altavoces de
un PC; el segundo escenario es un quiosco embebido dedicado.

## Product Purpose

Acompaña es un asistente local en español que identifica billetes, anuncia solo
denominaciones de alta confianza, cuenta dinero, lleva la billetera, pone
recordatorios y cuentas simples, y responde por voz. Está pensado **manos libres
primero**: un botón grande abre el micrófono, la persona habla y oye la
respuesta. La página visual existe para acompañantes, evaluación y recuperación.

## Positioning

El asistente local dirige la interacción, pero los hechos financieros y
temporales salen de rutas determinísticas y del pipeline de visión entrenado, no
de la generación de Ollama. Cada llamada queda trazada como su propio chat, y cada bucle
importante tiene una métrica local y un autodiagnóstico cerrado.

## Operating Context

Navegador de escritorio o quiosco en `localhost`, un billete por vez,
push-to-talk con botón o Espacio, palabra clave “Acompaña” en manos libres y voz
automática tras detecciones estables por encima de 0,90 de confianza. No
requiere internet.

## Capabilities and Constraints

- Siete denominaciones: 1.000, 2.000, 5.000, 10.000, 20.000, 50.000 y 100.000
  COP.
- La visión usa dos etapas: un detector YOLO26n de una clase (mAP50-95 0,9552)
  y un clasificador de recortes de 224 px con cuatro rotaciones (exactitud de
  test 0,9959; vertical 0,9975). Ambos artefactos son obligatorios: si falta
  uno, la visión no arranca y la app lo reporta.
- Las cajas y la voz solo se emiten con confianza combinada **≥ 0,90**. Por
  debajo del umbral, la app pide acercarse; nunca afirma una denominación. Las
  cajas menores de 120 px no se anuncian.
- La voz usa Vosk español y Piper `es_MX-ald-medium`.
- Ollama (`eco-lfm2.5:latest`) es la conversación local; no decide acciones
  críticas.
- El router TF-IDF de 32 clases elige la tool, igual que Eco Android.
- El OCR fue retirado: no hay Tesseract ni ruta “leer texto”.
-   determinística de herramientas, navegación, ajustes y rutas de respaldo.
- Conteo, contabilidad de bolsillo, registro de gastos, cálculo de vueltos y
  recordatorios locales son determinísticos y se guardan en `data/`.
- **Una llamada, un chat:** cada llamada al asistente crea un chat con pregunta,
  respuesta, acción, fuente, latencia y estado. Un chat se puede continuar de
  forma explícita; el flujo nunca mezcla llamadas en silencio.
- **Herramienta de hora:** la intención temporal se detecta de forma
  determinística, `system_time` lee el reloj y la zona horaria del servidor, y
  Ollama solo redacta ese resultado; si Ollama se desvía o no está, se usa la
  frase determinística.
- **Detección de actividad de voz:** un filtro pasa-altos de 120 Hz y un VAD con
  piso de ruido adaptativo separan voz de ruido, muestran Voz/Ruido, cierran la
  orden tras ~0,9 s de silencio o 6 s máximo y limpian el reconocedor tras 7 s
  sin habla. Cada orden empieza con “Acompaña”; el micrófono sigue escuchando,
  la orden se procesa al detectar silencio y la respuesta se dice en voz alta.
  Para otra orden volvés a decir “Acompaña”. La cámara sigue en vivo mientras
  hablás o el asistente responde; la inferencia baja a 3 FPS durante la escucha
  para no competir con el ASR. “Termina de escuchar” procesa la orden pendiente
  en vez de mandar esa frase al asistente.
- **Modo conteo:** B activa/desactiva y Enter o “Contar este” suma el billete que
  está delante, incluidos dos billetes iguales seguidos. Los billetes iguales
  también cuentan tras una ausencia corta de 0,6 s. Al sumar, el anuncio dice
  solo la denominación y el total; el desglose por denominación se dice al
  terminar. Las frases claras de terminar se resuelven al instante y las
  variantes ambiguas las resuelve el router determinístico o piden aclaración.
- **Cinco vistas accesibles:** Ahora, Chats, Métricas, Ajustes y Ayuda. Las
  pestañas usan ARIA, foco móvil, regiones vivas, una guía hablada de 6 pasos y
  atajos de teclado.
- **Métricas de evaluación:** visión, asistente, ASR, TTS, activación de manos
  libres, eventos de interfaz, recursos, eventos recientes, exportación JSON/CSV
  y autodiagnóstico cerrado.
- **Navegación y configuración por voz:** abrir chats/métricas/ajustes/ayuda, leer
  la pantalla, informar el estado del sistema, ejecutar el autodiagnóstico,
  cambiar umbral, anuncios, voz de interfaz, bajo consumo y contexto.
- **Shell offline:** fuentes, estilos, scripts, manifest y service worker
  locales; sin peticiones externas. La API y los WebSocket nunca se cachean.
- Sin cuenta en la nube, sin requisito de internet, sin API externa y sin
  almacenamiento persistente de imágenes en tiempo de ejecución.

## Brand Commitments

Español, conciso y comprensivo sin infantilizar. El nombre Acompaña y la tarea
de baja visión son vinculantes. Lenguaje visual: una “linterna” ámbar cálida
sobre una superficie nocturna profunda, tipografía grande, etiquetas mono y
contraste alto; no un tablero genérico ni una copia de la página anterior de
papel y tinta.

## Evidence on Hand

- `models/vision/billetes_detector.onnx` y `billetes_classifier.onnx`:
  artefactos reentrenados en Kaggle, con reportes en `training/`.
- `assets/samples/`: muestras reales de 20.000, 10.000 y dos billetes para smoke
  tests.
- `training/TEST_REPORT.md`: métricas de detector/clasificador, estrés por
  distancia y la captura real de 10.000 que motivó el recorte adaptativo.
- `docs/architecture.md`, `docs/models.md`, `docs/accessibility.md`,
  `docs/metrics.md`, `docs/embedded.md`: documentación vigente del producto y su
  evaluación.
- `docs/history/optimization/`: evidencia previa de despliegue de LFM en Orange
  Pi 4A; no se presenta como rendimiento del PC.

## Product Principles

- Nunca inventar una denominación ni el contenido de un OCR.
- La incertidumbre produce una indicación, no una adivinanza confiada.
- La visión sigue en vivo mientras la inferencia se mantiene acotada por
  contrapresión.
- Los controles esenciales funcionan aunque el LLM no esté disponible.
- Cada llamada al agente se puede revisar como un chat separado.
- Cada bucle crítico tiene una métrica y un autodiagnóstico.
- El audio se puede interrumpir de inmediato.
- Nada sale del equipo; no hay recursos externos en tiempo de ejecución.

## Accessibility & Inclusion

Manos libres primero, contraste visual alto (temas oscuro y claro), controles
grandes, escalado de texto, soporte de movimiento reducido, navegación por
teclado, foco visible, landmarks y regiones vivas para lectores de pantalla,
alternativas de texto para la voz y alternativas de voz para los resultados
visuales. La guía de primera vez es hablada y se puede repetir; las órdenes de
voz pueden navegar la página y cambiar ajustes. “Un billete por vez” es una
indicación explícita, no lógica de negocio oculta.
