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

llama_pid=''
cleanup() {
  if [ -n "$llama_pid" ]; then
    kill "$llama_pid" 2>/dev/null || true
    wait "$llama_pid" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if ! curl -fsS --max-time 1 http://127.0.0.1:8080/health >/dev/null 2>&1; then
  if [ ! -x vendor/llama.cpp/build/bin/llama-server ] || [ ! -f models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf ]; then
    printf 'Run make models && make build-llama first.\n' >&2
    exit 1
  fi
  export LD_LIBRARY_PATH="$PWD/vendor/llama.cpp/build/bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  threads="${LLAMA_THREADS:-6}"
  mkdir -p logs
  vendor/llama.cpp/build/bin/llama-server \
    -m models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf \
    --host 127.0.0.1 --port 8080 -c 4096 -t "$threads" -tb "$threads" -ngl 0 \
    --jinja --no-webui > logs/llama-server.log 2>&1 &
  llama_pid=$!
  for _ in $(seq 1 90); do
    if curl -fsS --max-time 1 http://127.0.0.1:8080/health >/dev/null 2>&1; then
      break
    fi
    if ! kill -0 "$llama_pid" 2>/dev/null; then
      printf 'llama-server failed; see logs/llama-server.log\n' >&2
      exit 1
    fi
    sleep 1
  done
fi

host="${ACOMPANA_HOST:-127.0.0.1}"
port="${ACOMPANA_PORT:-8010}"
if [ -z "${VOSK_MODEL:-}" ] && [ -f models/voice/vosk-model-es-0.42/am/final.mdl ]; then
  export VOSK_MODEL="$PWD/models/voice/vosk-model-es-0.42"
fi
printf 'Acompaña: http://127.0.0.1:%s (bind %s)\n' "$port" "$host"
"$PYTHON_BIN" -m uvicorn app.main:app --host "$host" --port "$port"
