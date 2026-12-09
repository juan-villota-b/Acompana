#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models/{voice,vision,llm,ocr}

if [ ! -f models/voice/vosk-model-small-es-0.42/am/final.mdl ]; then
  curl -fL --retry 3 'https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip' -o models/voice/vosk-model-small-es-0.42.zip
  unzip -q -o models/voice/vosk-model-small-es-0.42.zip -d models/voice
fi

if [ "${ACOMPANA_VOSK_LARGE:-0}" = "1" ] && [ ! -f models/voice/vosk-model-es-0.42/am/final.mdl ]; then
  curl -fL --retry 3 'https://alphacephei.com/vosk/models/vosk-model-es-0.42.zip' -o models/voice/vosk-model-es-0.42.zip
  unzip -q -o models/voice/vosk-model-es-0.42.zip -d models/voice
fi

if [ ! -f models/voice/vits-piper-es_MX-ald-medium/es_MX-ald-medium.onnx ]; then
  curl -fL --retry 3 'https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-es_MX-ald-medium.tar.bz2' -o models/voice/vits-piper-es_MX-ald-medium.tar.bz2
  tar -xjf models/voice/vits-piper-es_MX-ald-medium.tar.bz2 -C models/voice
fi

if [ ! -f models/ocr/spa.traineddata ]; then
  curl -fL --retry 3 'https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/spa.traineddata' -o models/ocr/spa.traineddata
fi

if [ "$(stat -c %s models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf 2>/dev/null || printf 0)" != 695751488 ]; then
  curl -fL --retry 3 'https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF/resolve/main/LFM2.5-1.2B-Instruct-Q4_0.gguf' -o models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf
fi

if [ ! -f models/vision/billetes_yolo26n.onnx ]; then
  source_model="${ACOMPANA_YOLO_ONNX:-}"
  if [ -n "$source_model" ] && [ -f "$source_model" ]; then
    cp "$source_model" models/vision/billetes_yolo26n.onnx
  else
    printf 'Place the trained YOLO26n ONNX at models/vision/billetes_yolo26n.onnx or set ACOMPANA_YOLO_ONNX.\n' >&2
    exit 1
  fi
fi

# Optional two-stage artifacts produced by the Kaggle training lanes.
for artifact in training/classifier/artifacts/billetes_classifier.onnx training/detector/artifacts/billetes_detector.onnx; do
  if [ -f "$artifact" ]; then
    cp "$artifact" "models/vision/$(basename "$artifact")"
  fi
done

printf 'Model files ready:\n'
stat -c '%n %s bytes' \
  models/vision/billetes_yolo26n.onnx \
  models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf \
  models/ocr/spa.traineddata \
  models/voice/vits-piper-es_MX-ald-medium/es_MX-ald-medium.onnx \
  models/voice/vosk-model-small-es-0.42/am/final.mdl
