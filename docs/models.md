# Modelos de Acompaña

Este documento describe **los modelos que usa la aplicación en tiempo de
ejecución**: qué archivo carga cada uno, qué contrato de entrada y salida
expone, cómo se combinan sus resultados y qué límites tienen. Las métricas de
entrenamiento y los protocolos de evaluación viven en `training/`.

## Resumen

| Función | Artefacto | Ruta de ejecución | Runtime | Tamaño aproximado |
|---|---|---|---|---|
| Detectar cajas de billetes | YOLO26n, 1 clase `billete` | `models/vision/billetes_detector.onnx` | ONNX Runtime CPU | 9,9 MB |
| Clasificar la denominación | YOLO26n-cls, 7 clases | `models/vision/billetes_classifier.onnx` | ONNX Runtime CPU | 6,2 MB |
| Respaldo de visión | YOLO26n, 7 clases | `models/vision/billetes_yolo26n.onnx` | ONNX Runtime CPU | 9,9 MB |
| Voz a texto (ASR) | Vosk español 0.42 | `models/voice/vosk-model-small-es-0.42/` o `vosk-model-es-0.42/` | Vosk / Kaldi | 58 MB / 2,3 GB en disco |
| Texto a voz (TTS) | Piper `es_MX-ald-medium` | `models/voice/vits-piper-es_MX-ald-medium/` | piper-tts | ~79 MB |
| Leer texto impreso | Tesseract 5, español | `models/ocr/spa.traineddata` | Tesseract | ~2 MB |
| Conversación | LFM2.5-1.2B-Instruct Q4_0 | `models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf` | llama.cpp | 696 MB |

`models/` no se versiona: `make models` descarga los artefactos públicos y copia
los ONNX de visión producidos por los carriles de `training/`.

## Visión: detector de cajas + clasificador

La app usa un pipeline de **dos etapas** cuando existe el clasificador. La
primera etapa localiza; la segunda decide la denominación. Separar las tareas
mejora el recall en billetes verticales, pequeños o rotados frente al detector
de siete clases original.

```text
JPEG de la cámara
      │
      ▼
Detector de cajas (1 clase)          caja normalizada + confianza de caja
      │
      ├─ borde del 3 % si el billete llena el cuadro
      ▼
Recorte adaptativo                   margen 0 % si la caja mide ≥ 160 px;
      │                              margen 5 % si es más pequeña
      ▼
Clasificador de recortes (7 clases)  probabilidad por denominación
      │
      ▼
P(caja) × P(clase)  ──>  umbral 0,90  ──>  anuncio de voz
```

### Etapa 1 — detector de cajas

- **Archivo:** `models/vision/billetes_detector.onnx`.
- **Origen:** `training/detector/artifacts/billetes_detector.onnx`.
- **Arquitectura:** YOLO26n de una sola clase, `billete`.
- **Entrada:** `[1, 3, 640, 640]`, RGB, `float32`, valores `0..1`.
- **Salida:** `[1, 300, 6]`, end-to-end, sin NMS externo:
  `x1, y1, x2, y2, score, class_id`.
- **Contrato verificado:** `onnx.checker` correcto; metadatos
  `names={0: 'billete'}`; opset 17.
- **Entrenamiento:** 50 épocas, 2,822 h, Tesla T4, Ultralytics 8.4.220.
- **Métricas:** mAP50-95 0,9552 en test; 0,9480 en validación; 0,9530 y 0,9520
  en test rotado 90° y 270°.
- **Recall de instancia a confianza ≥ 0,90:** 0,9373 en test general, 0,9272 en
  vertical y 0,6556 en billetes pequeños.
- **Borde de calibración:** se añade un 3 % del lado mayor antes de la
  inferencia. Sin ese borde, los primeros planos que llenan el cuadro bajaban a
  0,54 de acierto en la muestra de 20.000; con él suben a 0,98.

El detector **no clasifica** la denominación y **no verifica autenticidad**.

### Etapa 2 — clasificador de denominación

- **Archivo:** `models/vision/billetes_classifier.onnx`.
- **Origen:** `training/classifier/artifacts/billetes_classifier.onnx`.
- **Arquitectura:** YOLO26n-cls afinado para 7 clases.
- **Entrada:** `[1, 3, 224, 224]`, RGB, `float32`.
- **Salida:** `[1, 7]`, softmax ya aplicado.
- **Preprocesado:** se rellena el recorte a un cuadrado de 256 px con gris 114,
  se redimensiona a 224 px y se normaliza solo con `/255`. **No** se usan la
  media ni la desviación de ImageNet.
- **Rotaciones:** se clasifican las cuatro orientaciones (0°, 90°, 180°, 270°) y
  se conserva la de mayor probabilidad.
- **Métricas:** exactitud 0,9959 en test real y 0,9975 en test vertical; 0,9978
  en validación real. El error 20.000→5.000 fue 0/374 en test real.

Orden de clases del ONNX, que debe coincidir con el índice del detector:

| Índice | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| COP | 100.000 | 5.000 | 50.000 | 10.000 | 2.000 | 20.000 | 1.000 |

### Confianza combinada y guardias

La app no usa la confianza del detector ni la del clasificador por separado.
Anuncia una denominación solo cuando se cumplen **todas** estas condiciones:

1. `P(caja) × P(clase) ≥ umbral` (0,90 por defecto, configurable entre 0,50 y
   0,995).
2. La caja mide al menos 120 px en su lado mayor.
3. No hay ambigüedad fuerte entre 5.000 y 10.000/20.000: si la mejor clase es
   5.000, la segunda es 10.000 o 20.000 y el margen es menor que 0,60, no se
   anuncia.
4. Hay una sola denominación estable en dos fotogramas consecutivos.

Si la confianza combinada queda entre 0,55 y el umbral, el resultado se devuelve
como **candidato** y la app pide acercar el billete o mejorar la luz. Nunca se
adivina una denominación. La confirmación temporal y el antirrebote viven en
`app/temporal.py`; la lógica de negocio del conteo, en `app/ledger.py`.

### Respaldo de siete clases

`models/vision/billetes_yolo26n.onnx` es el detector original de siete
denominaciones. Se usa como respaldo si falta el clasificador o si se define
`ACOMPANA_TWO_STAGE=0`. Tiene el mismo contrato `[1, 3, 640, 640]` →
`[1, 300, 6]`, pero su recall a confianza ≥ 0,90 en el test nuevo es 0,7156,
muy por debajo del pipeline de dos etapas (0,9373). La app lo mantiene para no
quedar sin visión si un artefacto nuevo no está. La ficha completa está en
[`model-cards/yolo26n-v2.md`](model-cards/yolo26n-v2.md).

## Voz

### Voz a texto: Vosk

- **Modelo pequeño:** `vosk-model-small-es-0.42`, 39 MB comprimido y 58 MB en
  disco. Es el valor por defecto de `app/config.py`.
- **Modelo grande:** `vosk-model-es-0.42`, 1,4 GB comprimido y 2,3 GB en disco.
  `scripts/run_mvp.sh` lo usa automáticamente si existe; también se puede forzar
  con `VOSK_MODEL=/ruta/al/modelo`.
- **Entrada:** PCM16 mono a 16 kHz por WebSocket.
- **Licencia:** Apache 2.0.

El modelo grande mejora la transcripción de frases largas y nombres; el pequeño
basta para órdenes cortas. El ASR no decide nada: su texto pasa por las rutas
determinísticas del agente.

### Texto a voz: Piper

- **Modelo:** `vits-piper-es_MX-ald-medium`.
- **Entrada:** texto en español; **salida:** WAV mono a 22.050 Hz.
- **Runtime:** `piper-tts`, que carga el ONNX y `espeak-ng-data` incluidos.
- **Caché:** `app/voice.py` guarda hasta 32 síntesis para repetir sin volver a
  inferir.
- **Licencia:** revisar la `MODEL_CARD` incluida; el runtime `piper-tts` es
  GPLv3.

## OCR: Tesseract 5

- **Datos:** `models/ocr/spa.traineddata`, de `tessdata_fast`.
- **Entrada:** el último frame JPEG en memoria; nunca se guarda en disco.
- **Salida:** texto y confianza media. Por debajo de 30 % de confianza o sin
  palabras significativas, se devuelve texto vacío para no inventar contenido.
- **Licencia:** Apache 2.0.

## Conversación: LFM2.5-1.2B-Instruct

- **Archivo:** `models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf`, 695.751.488 bytes.
- **Runtime:** `llama-server` de `llama.cpp`, escuchando en
  `127.0.0.1:8080`, contexto 4096, 6 hilos.
- **Uso:** conversación abierta y redacción de resultados de herramientas.
- **Regla de diseño:** el LLM **no** decide denominaciones, conteos, vueltas,
  recordatorios ni horas. Esas rutas son determinísticas en `app/agent.py`; si
  el LLM falla, la app falla cerrada y usa la frase determinística.
- **Licencia:** LFM Open License v1.0.

El agente se inicia con `make run` o con `scripts/build_llama.sh`; el *watchdog*
de `app/main.py` lo reinicia si se cae mientras la app está viva.

## Licencias y atribución

| Componente | Licencia | Nota |
|---|---|---|
| Artefactos YOLO26n (detector y clasificador) | AGPL-3.0 | Metadatos Ultralytics. |
| Vosk español 0.42 | Apache 2.0 | Modelos de Alphacephei. |
| Piper `es_MX-ald-medium` | Revisar `MODEL_CARD` | Voces de Rhasspy; runtime GPLv3. |
| LFM2.5-1.2B-Instruct | LFM Open License v1.0 | Pesos de Liquid AI. |
| Tesseract y `tessdata_fast` | Apache 2.0 | Datos de idioma español. |
| llama.cpp | MIT | Motor de inferencia local. |

## Qué no hacen estos modelos

- No verifican autenticidad ni detectan billetes falsos.
- No cuentan montones ni billetes superpuestos de forma confiable.
- No leen texto con calidad garantizada bajo reflejos o poca luz.
- No garantizan una denominación si la caja es pequeña o el clasificador duda:
  en esos casos la respuesta correcta es pedir acercar el billete.
- Las métricas se midieron en el PC de desarrollo; no son un benchmark del
  equipo embebido. La latencia y el consumo deben medirse en el hardware final.
