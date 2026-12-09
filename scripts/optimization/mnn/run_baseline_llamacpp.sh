#!/usr/bin/env bash
# Sequential llama.cpp baseline for the LFM2.5-1.2B A/B.
#
# MUST be started by the orchestrator inside a MemoryMax-contained transient
# service. Direct SSH execution is refused by the container guard.
#
# Two phases:
#   PHASE=screen   4/6/8-thread screening at pp2048 / decode at depth 2048,
#                  n_ctx 2176. Mandatory before confirmation.
#   PHASE=confirm  At the thread count selected by select_threads.py:
#                    primary      prefill 7680 + decode 512 at depth 7680
#                                 (n_ctx 8192, exact 8K)
#                    comparison   prefill 8192 + decode 128 at depth 8192
#                                 (n_ctx 8320, secondary)
#
# It never downloads, never changes the governor, never uses sudo, never kills
# a process and never retries. `-fa on` is mandatory: if this llama-bench does
# not accept the on/off/auto syntax, the script aborts instead of guessing a
# numeric alias.
#
# Exit codes:
#   0  requested phase completed
#   2  preflight failed (llama-bench syntax, tools, RAM, phase)
#   3  llama-bench or GGUF model not found
#   4  a benchmark child failed
#   5  resource gate refused a case (not a crash)
#   20-25 fail-closed preflight failures (see lib_preflight.sh)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_preflight.sh
source "$SCRIPT_DIR/lib_preflight.sh"

require_container

MNN_ROOT="${MNN_ROOT:-$HOME/llama-opt/mnn}"
LLAMA_BENCH="${LLAMA_BENCH:-$HOME/llama.cpp/build/bin/llama-bench}"
GGUF_QAD="${GGUF_QAD:-}"
GGUF_Q4_0="${GGUF_Q4_0:-}"
RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
CAMPAIGN="$MNN_ROOT/results/$RUN_ID"
PHASE="${PHASE:-}"
SCREEN_THREADS="${SCREEN_THREADS:-4 6 8}"
COOLDOWN_S="${COOLDOWN_S:-10}"
SELECTION="$CAMPAIGN/selection.json"

log() { printf '[%s] %s\n' "$(date -u +%H:%M:%SZ)" "$*"; }
die() { local code="$1"; shift; printf 'error: %s\n' "$*" >&2; exit "$code"; }
mem_available_mb() { awk '/^MemAvailable:/ { printf "%d\n", $2 / 1024 }' /proc/meminfo; }

case "$PHASE" in
    screen) OUT="$CAMPAIGN/llamacpp/screen" ;;
    confirm) OUT="$CAMPAIGN/llamacpp" ;;
    *) die 2 "set PHASE=screen or PHASE=confirm (got '${PHASE}')" ;;
esac
mkdir -p "$OUT"

# ---------------------------------------------------------------- preflight
log "phase=$PHASE"
[[ -x "$LLAMA_BENCH" ]] || die 3 "missing $LLAMA_BENCH (set LLAMA_BENCH=...)"
command -v python3 >/dev/null 2>&1 || die 2 "missing python3"

HELP="$("$LLAMA_BENCH" --help 2>&1 || true)"
if ! grep -q -- '<on|off|auto>' <<< "$HELP"; then
    die 2 "this llama-bench does not accept '-fa on|off|auto'; upgrade it instead of guessing numeric aliases"
fi

require_thermal_headroom
require_disk "$MNN_ROOT" 1024 10000
check_protected_services
check_no_external_activity

avail="$(mem_available_mb)"
(( avail >= 900 )) || die 2 "only ${avail} MiB available; need >= 900 MiB"
GOVERNOR="$(governor_snapshot)"
log "mem available: ${avail} MiB; governor recorded (unchanged): ${GOVERNOR}"

discover() {
    local tag="$1"
    find "$HOME" -maxdepth 4 -type f -iname '*LFM2.5*1.2B*.gguf' 2>/dev/null \
        | grep -i -- "$tag" | head -n 1 || true
}

[[ -n "$GGUF_QAD" ]] || GGUF_QAD="$(discover qad)"
[[ -n "$GGUF_Q4_0" ]] || GGUF_Q4_0="$(discover q4_0)"
[[ -n "$GGUF_QAD" || -n "$GGUF_Q4_0" ]] || die 3 "no LFM2.5-1.2B GGUF found; set GGUF_QAD and/or GGUF_Q4_0"
[[ -z "$GGUF_QAD" || -f "$GGUF_QAD" ]] || die 3 "GGUF_QAD is not a file: $GGUF_QAD"
[[ -z "$GGUF_Q4_0" || -f "$GGUF_Q4_0" ]] || die 3 "GGUF_Q4_0 is not a file: $GGUF_Q4_0"
log "QAD:   ${GGUF_QAD:-<none>}"
log "Q4_0:  ${GGUF_Q4_0:-<none>}"

if [[ "$PHASE" == "confirm" ]]; then
    require_selection "$SELECTION"
fi

# --------------------------------------------------------------- environment
{
    printf '\n=== phase=%s utc=%s ===\n' "$PHASE" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf 'run_id=%s\n' "$RUN_ID"
    printf 'host=%s\n' "$(uname -srm)"
    printf 'container=%s\n' "$LLAMA_OPT_CONTAINER"
    printf 'governor_recorded=%s\n' "$GOVERNOR"
    printf 'llama_bench=%s\n' "$LLAMA_BENCH"
    printf 'llama_bench_sha256=%s\n' "$(sha256sum "$LLAMA_BENCH" | awk '{ print $1 }')"
    if command -v git >/dev/null 2>&1; then
        repo="$(git -C "$(dirname "$LLAMA_BENCH")/../.." rev-parse HEAD 2>/dev/null || true)"
        printf 'llama_cpp_commit=%s\n' "${repo:-unknown}"
    fi
    printf 'flash_attn=on\n'
    printf 'gguf_qad=%s\n' "$GGUF_QAD"
    printf 'gguf_q4_0=%s\n' "$GGUF_Q4_0"
} >> "$CAMPAIGN/llamacpp/environment.txt"
log "environment recorded: $CAMPAIGN/llamacpp/environment.txt"

# ------------------------------------------------------------------ helpers
write_case() {
    local dir="$1" name="$2" phase="$3" metric="$4" model="$5" pp="$6" tg="$7" n_ctx="$8" threads="$9"
    printf '{"phase":"%s","runtime":"llamacpp","model":"%s","case":"%s","metric":"%s","pp":%d,"tg":%d,"n_ctx":%d,"threads":%d,"flash_attn":"on"}\n' \
        "$phase" "$model" "$name" "$metric" "$pp" "$tg" "$n_ctx" "$threads" > "$dir/$name.case.json"
}

need_mb_for() {
    if (( $1 >= 8192 )); then printf '1400\n'; else printf '900\n'; fi
}

run_case() {
    local dir="$1" name="$2" phase="$3" metric="$4" model="$5" file="$6"
    local pp="$7" tg="$8" depth="$9" threads="${10}" rep="${11}" n_ctx="${12}"
    local json="$dir/$name.json" meta="$dir/$name.meta.json" stdout="$dir/$name.stdout.txt"
    local need
    need="$(need_mb_for "$n_ctx")"

    avail="$(mem_available_mb)"
    if (( avail < need )); then
        log "SKIP $name: ${avail} MiB < ${need} MiB"
        printf '{"skipped": true, "reason": "low_mem", "mem_available_mb": %s}\n' "$avail" > "$meta"
        return 5
    fi

    local -a args=(-m "$file" -t "$threads" -r "$rep" -fa on)
    if (( depth > 0 )); then
        args+=(-p 0 -n "$tg" -d "$depth")
    else
        args+=(-p "$pp" -n 0)
    fi
    args+=(-o json)

    log "case $name: pp=$pp tg=$tg depth=$depth threads=$threads rep=$rep n_ctx=$n_ctx"
    sleep "$COOLDOWN_S"
    if ! RSS_OUT="$meta" python3 "$MNN_ROOT/run_with_rss.py" \
        "$LLAMA_BENCH" "${args[@]}" > "$json" 2> "$stdout"; then
        tail -n 40 "$stdout" >&2 || true
        die 4 "llama-bench failed for $name (see $stdout); inspect, do not retry blindly"
    fi
    [[ -s "$json" ]] || die 4 "llama-bench produced no JSON for $name"
    write_case "$dir" "$name" "$phase" "$metric" "$model" "$pp" "$tg" "$n_ctx" "$threads"
    log "ok $name"
}

selected_thread() {
    local label="$1"
    python3 - "$SELECTION" "$label" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
entry = data.get("llamacpp", {}).get(sys.argv[2])
if not entry:
    raise SystemExit(1)
value = entry.get("selected_thread")
if not isinstance(value, int) or value not in (4, 6, 8):
    raise SystemExit(1)
print(value)
PY
}

# ------------------------------------------------------------------- phases
set +e
rc=0
if [[ "$PHASE" == "screen" ]]; then
    for pair in "qad:$GGUF_QAD" "q4_0:$GGUF_Q4_0"; do
        label="${pair%%:*}"
        model="${pair#*:}"
        [[ -n "$model" ]] || continue
        for t in $SCREEN_THREADS; do
            run_case "$OUT" "$label-pp2048-t$t" "screen" "prefill" "$label" "$model" \
                2048 0 0 "$t" 1 2176
            rc=$?
            (( rc != 0 )) && break
            run_case "$OUT" "$label-tg128-d2048-t$t" "screen" "decode" "$label" "$model" \
                2048 128 2048 "$t" 1 2176
            rc=$?
            (( rc != 0 )) && break
        done
        (( rc != 0 )) && break
    done
else
    mkdir -p "$OUT/primary" "$OUT/comparison"
    for pair in "qad:$GGUF_QAD" "q4_0:$GGUF_Q4_0"; do
        label="${pair%%:*}"
        model="${pair#*:}"
        [[ -n "$model" ]] || continue
        if ! t="$(selected_thread "$label")"; then
            die "$PF_SELECTION" "selection.json has no llamacpp.$label.selected_thread; screen this model first"
        fi
        log "selected llama.cpp thread for $label: $t"
        run_case "$OUT/primary" "$label-pp7680-t$t" "primary" "prefill" "$label" "$model" \
            7680 0 0 "$t" 1 8192
        rc=$?
        if (( rc == 0 )); then
            run_case "$OUT/primary" "$label-tg512-d7680-t$t" "primary" "decode" "$label" "$model" \
                7680 512 7680 "$t" 1 8192
            rc=$?
        fi
        if (( rc == 0 )); then
            run_case "$OUT/comparison" "$label-pp8192-t$t" "comparison" "prefill" "$label" "$model" \
                8192 0 0 "$t" 1 8320
            rc=$?
        fi
        if (( rc == 0 )); then
            run_case "$OUT/comparison" "$label-tg128-d8192-t$t" "comparison" "decode" "$label" "$model" \
                8192 128 8192 "$t" 1 8320
            rc=$?
        fi
        (( rc != 0 )) && break
    done
fi
set -e

printf 'phase=%s rc=%s\n' "$PHASE" "$rc" | tee "$OUT/summary.txt"
log "results: $OUT"
if (( rc == 4 )); then
    exit 4
fi
if (( rc != 0 )); then
    exit 5
fi
exit 0
