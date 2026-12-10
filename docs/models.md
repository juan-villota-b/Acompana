# Modelos

Todo corre en el equipo. `models/` no se versiona; se prepara con
`scripts/download_models.sh` y Ollama.

| Función | Modelo | Ruta / runtime | Tamaño | Licencia |
|---|---|---|---:|---|
| Billetes | YOLO26n 1 clase + clasificador 7 clases | `models/vision/*.onnx` + ONNX Runtime | ~16 MB | Proyecto Acompaña |
| Voz a texto | Vosk español small 0.42 | `models/voice/vosk-model-small-es-0.42` | ~58 MB | Apache 2.0 |
| Texto a voz | Piper `es_MX-ald-medium` | `models/voice/vits-piper-es_MX-ald-medium` | ~63 MB | MIT / voz |
| Router | TF-IDF + regresión logística | `app/nlu/intent_model.json` | 5,2 MB | Proyecto Acompaña |
| Conversación | Ollama `eco-lfm2.5:latest` | `127.0.0.1:11434` | ~696 MB | Según modelo |

## Visión

- Detector de una clase y clasificador de siete denominaciones.
- ONNX Runtime en CPU, sin OCR y sin servicios externos.
- Los artefactos se generan en `training/` y se copian a `models/vision/`.

## Voz

- **Vosk**: PCM16 16 kHz → texto; se usa en `/ws/asr`.
- **Piper**: texto → WAV; se usa en `/api/tts`.
- La app Android usa Moonshine/sherpa-onnx, pero el backend web mantiene
  Vosk/Piper para no duplicar el runtime nativo en el servidor.

## Router

- Mismo JSON que `Eco Android`: 32 clases, 18.000 features.
- Features idénticas: palabras `w:` + n-gramas de caracteres 3–5.
- Si la confianza es baja, el asistente pide aclaración.

## Ollama

```bash
ollama pull eco-lfm2.5:latest
# o
ollama pull llama3.2:3b
export OLLAMA_MODEL=llama3.2:3b
```

- Solo se usa para conversación abierta.
- No decide dinero, hora, conteo, vueltas, billetera ni recordatorios.
- Si no responde, el asistente usa un fallback local y falla cerrado.

## Preparación

```bash
make install
make models
make run
```

`make models` descarga Vosk y Piper y copia los ONNX de visión. Ollama se
gestiona aparte con `ollama serve`.
