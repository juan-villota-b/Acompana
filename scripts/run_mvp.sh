#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON_BIN=".venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3 || true)"
fi
if [ -z "$PYTHON_BIN" ] || [ ! -x "$PYTHON_BIN" ] \
  || [ ! -f models/vision/billetes_detector.onnx ] \
  || [ ! -f models/vision/billetes_classifier.onnx ]; then
  printf 'Run make install && make models first (two-stage vision artifacts required).\n' >&2
  exit 1
fi

host="${ACOMPANA_HOST:-127.0.0.1}"
port="${ACOMPANA_PORT:-8010}"
if [ -z "${VOSK_MODEL:-}" ] && [ -f models/voice/vosk-model-es-0.42/am/final.mdl ]; then
  export VOSK_MODEL="$PWD/models/voice/vosk-model-es-0.42"
fi
if ! curl -fsS --max-time 2 "${OLLAMA_BASE_URL:-http://127.0.0.1:11434}/api/tags" >/dev/null 2>&1; then
  printf 'Aviso: Ollama no responde en %s; la conversación usará el fallback local.\n' "${OLLAMA_BASE_URL:-http://127.0.0.1:11434}" >&2
fi
printf 'Acompaña: http://127.0.0.1:%s (bind %s)\n' "$port" "$host"
"$PYTHON_BIN" -m uvicorn app.main:app --host "$host" --port "$port"
