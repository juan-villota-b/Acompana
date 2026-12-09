#!/usr/bin/env bash
# Poll the Kaggle kernel and download only the artifact files.
# The kernel writes crops/runs to /kaggle/working; a full output download would
# include ~100k intermediate files. download_artifacts.py pages the output
# listing without rewriting the kernel log and saves only matching files.
set -u
KERNEL="juandavid03/acompana-clasificador-billetes"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG="$ROOT/kaggle_run.log"
ART="$ROOT/artifacts"
KAGGLE_PY="/home/juan-david/.espressif/tools/python/v5.4.4/venv/bin/python"
mkdir -p "$ART"
: > "$LOG"

download_artifacts() {
  local pattern="$1"
  echo "$(date -Is) downloading pattern=$pattern" >> "$LOG"
  "$KAGGLE_PY" "$ROOT/download_artifacts.py" \
    --kernel "$KERNEL" \
    --path "$ART" \
    --pattern "$pattern" \
    --page-size 200 >> "$LOG" 2>&1
  if find "$ART" -type f \( -name '*.onnx' -o -name 'best.pt' \) | grep -q .; then
    echo "$(date -Is) artifacts found after pattern=$pattern" >> "$LOG"
    return 0
  fi
  return 1
}

for attempt in $(seq 1 720); do
  ts="$(date -Is)"
  status="$(kaggle kernels status "$KERNEL" 2>&1)"
  echo "$ts attempt=$attempt $status" >> "$LOG"
  case "$status" in
    *COMPLETE*|*ERROR*|*CANCEL*)
      echo "$ts kernel finished; downloading artifacts" >> "$LOG"
      download_artifacts '^artifacts/' \
        || download_artifacts '(^|/)(billetes_classifier\.onnx|best\.pt|metrics\.json|classes\.json|onnx_check\.json|RUN_STATUS\.json|train_summary\.json|crop_summary\.json|test_predictions\.csv|train_results\.csv|train_args\.yaml|confusion_.*\.png|crop_samples\.jpg|stats\.json|data\.yaml|README\.md)$' \
        || { echo "$ts trying remote _output_.zip extraction" >> "$LOG"; "$KAGGLE_PY" "$ROOT/extract_remote_artifacts.py" --prefix artifacts/ >> "$LOG" 2>&1; } \
        || { echo "$ts ARTIFACTS_NOT_FOUND" >> "$LOG"; exit 3; }
      if ! find "$ART" -type f \( -name '*.onnx' -o -name 'best.pt' \) | grep -q .; then
        echo "$ts KEY_ARTIFACTS_MISSING" >> "$LOG"
        exit 4
      fi
      echo "DOWNLOAD_OK" >> "$LOG"
      exit 0
      ;;
  esac
  sleep 60
done
echo "TIMEOUT after 720 minutes" >> "$LOG"
exit 1
