#!/usr/bin/env bash
# serve.sh - single entry point for the recommended LFM2.5 server on the board.
#
#   serve.sh 1.2b            # UI on 0.0.0.0:8080 (default)
#   serve.sh 350m --api      # API only on 127.0.0.1:8080
#   serve.sh 350m --ctx 4096 --port 8081
#   serve.sh --print         # show the command without running it
#
# With no model argument it uses $LFM_MODEL (default 1.2b); also honours
# $LFM_CTX, $LFM_PORT and $LFM_MODE=ui|api, so the systemd unit only needs an
# EnvironmentFile to change the configuration.
#
# Defaults are the measured configuration from docs/history/optimization/: fa-gqa build
# (no OpenMP + GQA decode kernel), F16 KV, 6 threads.
set -Eeuo pipefail

BUILD=${LLAMA_BUILD:-$HOME/llama-opt/builds/fa-gqa}
MODELS=${LLAMA_MODELS:-$HOME/models}
CTX=${LFM_CTX:-8192}
PORT=${LFM_PORT:-8080}
MODE=${LFM_MODE:-ui}
MODEL=
PRINT=0

usage() {
    sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
}

while (( $# )); do
    case $1 in
        1.2b|1.2B)  MODEL=$MODELS/LFM2.5-1.2B-Instruct-Q4_0.gguf ;;
        350m|350M)  MODEL=$MODELS/LFM2.5-350M-Q4_0.gguf ;;
        --ctx)      CTX=$2; shift ;;
        --port)     PORT=$2; shift ;;
        --api)      MODE=api ;;
        --ui)       MODE=ui ;;
        --print)    PRINT=1 ;;
        -h|--help)  usage ;;
        *)          echo "unknown argument: $1" >&2; usage ;;
    esac
    shift
done

if [[ -z $MODEL ]]; then
    case ${LFM_MODEL:-1.2b} in
        1.2b|1.2B) MODEL=$MODELS/LFM2.5-1.2B-Instruct-Q4_0.gguf ;;
        350m|350M) MODEL=$MODELS/LFM2.5-350M-Q4_0.gguf ;;
        *) echo "bad LFM_MODEL: ${LFM_MODEL}" >&2; exit 2 ;;
    esac
fi

case $MODE in
    api) UI=0; HOST=127.0.0.1 ;;
    ui)  UI=1; HOST=0.0.0.0 ;;
    *)   echo "bad LFM_MODE: $MODE (ui|api)" >&2; exit 2 ;;
esac

[[ -r $MODEL ]] || { echo "model not found: $MODEL" >&2; exit 1; }
[[ -x $BUILD/bin/llama-server ]] || { echo "no llama-server in $BUILD/bin" >&2; exit 1; }

args=( -m "$MODEL" -c "$CTX" -t 6 -tb 6 -np 1 -fa on -ctk f16 -ctv f16 --jinja )
(( UI )) && args+=( --host "$HOST" --port "$PORT" ) || args+=( --no-webui --host "$HOST" --port "$PORT" )

if (( PRINT )); then
    printf 'LD_LIBRARY_PATH=%q %q' "$BUILD/bin" "$BUILD/bin/llama-server"
    printf ' %q' "${args[@]}"
    printf '\n'
    exit 0
fi

exec env LD_LIBRARY_PATH="$BUILD/bin" "$BUILD/bin/llama-server" "${args[@]}"
