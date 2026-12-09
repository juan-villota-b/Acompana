#!/usr/bin/env bash
# Acompaña · kiosco local. Abre siempre 127.0.0.1 para conservar el contexto
# seguro que exigen cámara y micrófono.
set -euo pipefail

export DISPLAY="${DISPLAY:-:0}"
xset s off 2>/dev/null || true
xset -dpms 2>/dev/null || true

exec brave-browser \
  --kiosk \
  --no-first-run \
  --no-default-browser-check \
  --user-data-dir="${HOME}/.config/acompania-kiosk" \
  --use-fake-ui-for-media-stream \
  --autoplay-policy=no-user-gesture-required \
  --app=http://127.0.0.1:8010/
