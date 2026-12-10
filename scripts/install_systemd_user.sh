#!/usr/bin/env bash
# Install the user-level systemd units for Acompaña on this machine.
#
# The repository can live anywhere: this script rewrites the WorkingDirectory,
# ExecStart and model paths in deploy/systemd-user/*.service to the current
# checkout before installing them under ~/.config/systemd/user.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
DRY_RUN="${1:-}"

if ! command -v systemctl >/dev/null 2>&1; then
  printf 'systemctl no está disponible. En macOS usá `make run`; en Windows usá WSL2.\n' >&2
  exit 1
fi

required=(
  "models/vision/billetes_detector.onnx"
  "models/vision/billetes_classifier.onnx"
  "models/llm/LFM2.5-1.2B-Instruct-Q4_0.gguf"
  "models/voice/vosk-model-small-es-0.42/am/final.mdl"
  "models/voice/vits-piper-es_MX-ald-medium/es_MX-ald-medium.onnx"
  "vendor/llama.cpp/build/bin/llama-server"
)

missing=0
for path in "${required[@]}"; do
  if [ ! -e "$path" ]; then
    printf 'Falta %s\n' "$path" >&2
    missing=1
  fi
done
if [ "$missing" -ne 0 ]; then
  printf '\nEjecutá primero:\n  make install\n  make models\n  make build-llama\n' >&2
  exit 1
fi

if [ "$DRY_RUN" = "--dry-run" ]; then
  UNIT_DIR="$(mktemp -d)"
else
  UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
fi
mkdir -p "$UNIT_DIR"

for unit in acompania-app.service acompania-llama.service; do
  source="deploy/systemd-user/$unit"
  target="$UNIT_DIR/$unit"
  if [ "$DRY_RUN" != "--dry-run" ] && [ -f "$target" ]; then
    cp "$target" "$target.bak.$(date +%s)"
  fi
  sed "s|%h/Documentos/Semestre_VIII/orange-pi|$ROOT|g" "$source" > "$target"
  printf 'Instalado %s\n' "$target"
done

if [ "$DRY_RUN" = "--dry-run" ]; then
  printf '\nDry-run: unidades generadas en %s; no se activó ningún servicio.\n' "$UNIT_DIR"
  exit 0
fi

systemctl --user daemon-reload
systemctl --user enable --now acompania-llama.service
systemctl --user enable --now acompania-app.service

printf '\nServicios activos. Comprobá con:\n'
printf '  systemctl --user status acompania-llama acompania-app\n'
printf '  curl -s http://127.0.0.1:8010/api/health\n'
printf '\nPara arrancar sin iniciar sesión gráfica:\n'
printf '  loginctl enable-linger "$USER"\n'
