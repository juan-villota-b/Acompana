#!/usr/bin/env bash
# Sequential MNN benchmark for LFM2.5-1.2B (HQQ4) on the Orange Pi 4A.
#
# MUST be started by the orchestrator inside a MemoryMax-contained transient
# service. Direct SSH execution is refused by the container guard.
#
# Two phases, one CPU-heavy process at a time:
#
#   PHASE=screen   4/6/8-thread screening at pp2048+tg128 (n_ctx 2176).
#                  Cheap, comparable, and mandatory before confirmation.
#   PHASE=confirm  At the thread count selected by select_threads.py:
#                    primary      pp7680 + tg512  (n_ctx 8192, exact 8K)
#                    comparison   pp8192 + tg128  (n_ctx 8320, secondary)
#                    coldstart    load + tuning + short generation
#                    quality      9 prompts, one process each, greedy
#
# The primary exact-8K case and the n_ctx=8320 comparison are different
# workloads. They are stored under different directories and tagged in every
# case file so they cannot be confused.
#
# The governor is recorded, never changed. No sudo, no retries, no kills.
#
# Exit codes:
#   0  requested phase completed
#   2  preflight failed (arch, tools, RAM, phase)
#   3  missing binary/model/config/prompt file
#   4  a benchmark child failed
#   5  resource gate refused a case (not a crash)
#   20-25 fail-closed preflight failures (see lib_preflight.sh)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_preflight.sh
source "$SCRIPT_DIR/lib_preflight.sh"

require_container

MNN_ROOT="${MNN_ROOT:-$HOME/llama-opt/mnn}"
BENCH="$MNN_ROOT/build/llm_bench"
DEMO="$MNN_ROOT/build/llm_demo"
CFG_2K="$MNN_ROOT/configs/lfm25-1.2b-2k.json"
CFG_8K="$MNN_ROOT/configs/lfm25-1.2b-8k.json"
CFG_Q="$MNN_ROOT/configs/lfm25-1.2b-quality.json"
PROMPTS_TSV="$MNN_ROOT/prompts/quality_prompts.tsv"
WORK="$MNN_ROOT/work"
RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
CAMPAIGN="$MNN_ROOT/results/$RUN_ID"
PHASE="${PHASE:-}"
SCREEN_THREADS="${SCREEN_THREADS:-4 6 8}"
COOLDOWN_S="${COOLDOWN_S:-10}"
WITH_QUALITY="${WITH_QUALITY:-1}"
SELECTION="$CAMPAIGN/selection.json"
THREADS_SEL=""

log() { printf '[%s] %s\n' "$(date -u +%H:%M:%SZ)" "$*"; }
die() { local code="$1"; shift; printf 'error: %s\n' "$*" >&2; exit "$code"; }
mem_available_mb() { awk '/^MemAvailable:/ { printf "%d\n", $2 / 1024 }' /proc/meminfo; }

case "$PHASE" in
    screen) OUT="$CAMPAIGN/mnn/screen" ;;
    confirm) OUT="$CAMPAIGN/mnn" ;;
    *) die 2 "set PHASE=screen or PHASE=confirm (got '${PHASE}')" ;;
esac
mkdir -p "$OUT" "$WORK"

# ---------------------------------------------------------------- preflight
log "phase=$PHASE"
[[ -x "$BENCH" ]] || die 3 "missing $BENCH (run build_mnn.sh)"
[[ -x "$DEMO" ]] || die 3 "missing $DEMO (run build_mnn.sh)"
for cfg in "$CFG_2K" "$CFG_8K" "$CFG_Q"; do
    [[ -f "$cfg" ]] || die 3 "missing config $cfg"
done
[[ -f "$PROMPTS_TSV" ]] || die 3 "missing $PROMPTS_TSV"
command -v python3 >/dev/null 2>&1 || die 2 "missing python3"

require_thermal_headroom
require_disk "$MNN_ROOT" 1024 10000
check_protected_services
check_no_external_activity

avail="$(mem_available_mb)"
(( avail >= 900 )) || die 2 "only ${avail} MiB available; need >= 900 MiB even for the 2K screen"
GOVERNOR="$(governor_snapshot)"
log "mem available: ${avail} MiB; governor recorded (unchanged): ${GOVERNOR}"

if [[ "$PHASE" == "confirm" ]]; then
    require_selection "$SELECTION"
    if ! THREADS_SEL="$(python3 - "$SELECTION" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
value = data.get("mnn", {}).get("selected_thread")
if not isinstance(value, int) or value not in (4, 6, 8):
    raise SystemExit(1)
print(value)
PY
    )"; then
        die "$PF_SELECTION" "selection.json has no valid mnn.selected_thread (4, 6 or 8)"
    fi
    log "selected MNN thread: ${THREADS_SEL}"
fi

# --------------------------------------------------------------- environment
{
    printf '\n=== phase=%s utc=%s ===\n' "$PHASE" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf 'run_id=%s\n' "$RUN_ID"
    printf 'host=%s\n' "$(uname -srm)"
    printf 'container=%s\n' "$LLAMA_OPT_CONTAINER"
    printf 'governor_recorded=%s\n' "$GOVERNOR"
    printf 'mem_total_kb=%s\n' "$(awk '/^MemTotal:/ { print $2 }' /proc/meminfo)"
    printf 'mem_available_kb=%s\n' "$(awk '/^MemAvailable:/ { print $2 }' /proc/meminfo)"
    printf 'swap_total_kb=%s\n' "$(awk '/^SwapTotal:/ { print $2 }' /proc/meminfo)"
    printf 'bench_sha256=%s\n' "$(sha256sum "$BENCH" | awk '{ print $1 }')"
    printf 'demo_sha256=%s\n' "$(sha256sum "$DEMO" | awk '{ print $1 }')"
    if [[ -f "$MNN_ROOT/build-info.txt" ]]; then
        grep -E '^(commit|pr|jobs|gcc|cmake|flags)=' "$MNN_ROOT/build-info.txt" || true
    fi
    for zone in /sys/class/thermal/thermal_zone*; do
        [[ -r "$zone/temp" ]] || continue
        printf '%s=%s\n' "$(cat "$zone/type" 2>/dev/null || basename "$zone")" "$(cat "$zone/temp")"
    done
} >> "$CAMPAIGN/mnn/environment.txt"
log "environment recorded: $CAMPAIGN/mnn/environment.txt"

# ------------------------------------------------------------------ helpers
write_case() {
    local dir="$1" name="$2" phase="$3" metric="$4" pp="$5" tg="$6" threads="$7"
    local n_ctx="${8:-$((pp + tg))}"
    printf '{"phase":"%s","runtime":"mnn","model":"HQQ4","case":"%s","metric":"%s","pp":%d,"tg":%d,"n_ctx":%d,"threads":%d}\n' \
        "$phase" "$name" "$metric" "$pp" "$tg" "$n_ctx" "$threads" > "$dir/$name.case.json"
}

need_mb_for() {
    if (( $1 >= 8192 )); then printf '1400\n'; else printf '900\n'; fi
}

run_case() {
    local dir="$1" name="$2" phase="$3" pp="$4" tg="$5" threads="$6" rep="$7" cfg="$8"
    local json="$dir/$name.json" meta="$dir/$name.meta.json" stdout="$dir/$name.stdout.txt"
    local need
    need="$(need_mb_for $((pp + tg)))"

    avail="$(mem_available_mb)"
    if (( avail < need )); then
        log "SKIP $name: ${avail} MiB available < ${need} MiB required"
        printf '{"skipped": true, "reason": "low_mem", "mem_available_mb": %s}\n' "$avail" > "$meta"
        return 5
    fi

    log "case $name: pp=$pp tg=$tg threads=$threads rep=$rep"
    sleep "$COOLDOWN_S"
    if ! RSS_OUT="$meta" python3 "$MNN_ROOT/run_with_rss.py" \
        "$BENCH" -m "$cfg" -t "$threads" -c 2 -fa 1 -qa 0 -mmp 1 \
        -pg "$pp,$tg" -rep "$rep" -load false -j "$json" > "$stdout" 2>&1; then
        tail -n 40 "$stdout" >&2 || true
        die 4 "llm_bench failed for $name (see $stdout); inspect, do not retry blindly"
    fi
    [[ -s "$json" ]] || die 4 "llm_bench produced no JSON for $name"
    write_case "$dir" "$name" "$phase" "combined" "$pp" "$tg" "$threads"
    log "ok $name"
}

thread_config() {
    local src="$1" dst="$2" threads="$3"
    python3 - "$src" "$dst" "$threads" <<'PY'
import json, sys
src, dst, threads = sys.argv[1], sys.argv[2], int(sys.argv[3])
data = json.load(open(src, encoding="utf-8"))
data["thread_num"] = threads
with open(dst, "w", encoding="utf-8") as handle:
    json.dump(data, handle, indent=2)
    handle.write("\n")
PY
}

# ------------------------------------------------------------------- phases
set +e
rc=0
if [[ "$PHASE" == "screen" ]]; then
    mkdir -p "$OUT"
    for t in $SCREEN_THREADS; do
        run_case "$OUT" "pp2048-tg128-t$t" "screen" 2048 128 "$t" 1 "$CFG_2K"
        rc=$?
        (( rc != 0 )) && break
    done
else
    mkdir -p "$OUT/primary" "$OUT/comparison" "$OUT/quality"
    run_case "$OUT/primary" "pp7680-tg512-nctx8192-t$THREADS_SEL" "primary" 7680 512 "$THREADS_SEL" 1 "$CFG_8K"
    rc=$?
    if (( rc == 0 )); then
        run_case "$OUT/comparison" "pp8192-tg128-nctx8320-t$THREADS_SEL" "comparison" 8192 128 "$THREADS_SEL" 1 "$CFG_8K"
        rc=$?
    fi
fi
set -e

if (( rc != 0 )); then
    printf 'phase=%s rc=%s\n' "$PHASE" "$rc" | tee "$OUT/summary.txt"
    if (( rc == 4 )); then
        exit 4
    fi
    exit 5
fi

# --------------------------------------------------- cold start and quality
if [[ "$PHASE" == "confirm" ]]; then
    thread_config "$CFG_2K" "$WORK/coldstart-t$THREADS_SEL.json" "$THREADS_SEL"
    printf '%s\n' "Responde solo: ok." > "$WORK/coldstart_prompt.txt"
    if ! RSS_OUT="$OUT/coldstart-2k.meta.json" python3 "$MNN_ROOT/run_with_rss.py" \
        "$DEMO" "$WORK/coldstart-t$THREADS_SEL.json" "$WORK/coldstart_prompt.txt" 16 \
        > "$OUT/coldstart-2k.stdout.txt" 2>&1; then
        die 4 "llm_demo coldstart failed; inspect, do not retry blindly"
    fi
    write_case "$OUT" "coldstart-2k" "confirm" "coldstart" 0 16 "$THREADS_SEL" 0
    log "ok coldstart-2k"

    quality_rc=0
    if [[ "$WITH_QUALITY" == "1" ]]; then
        thread_config "$CFG_Q" "$WORK/quality-t$THREADS_SEL.json" "$THREADS_SEL"
        while IFS=$'\t' read -r id prompt; do
            [[ -n "$id" ]] || continue
            printf '%s\n' "$prompt" > "$WORK/quality_prompt.txt"
            log "quality $id"
            if ! RSS_OUT="$OUT/quality/$id.meta.json" python3 "$MNN_ROOT/run_with_rss.py" \
                "$DEMO" "$WORK/quality-t$THREADS_SEL.json" "$WORK/quality_prompt.txt" 300 \
                > "$OUT/quality/$id.stdout.txt" 2>&1; then
                log "warning: quality case $id failed"
                quality_rc=4
            fi
            sleep 2
        done < "$PROMPTS_TSV"
    fi
    if (( quality_rc != 0 )); then
        printf 'phase=%s rc=4 (quality)\n' "$PHASE" | tee "$OUT/summary.txt"
        exit 4
    fi
fi

printf 'phase=%s rc=0 thread=%s\n' "$PHASE" "${THREADS_SEL:-screen}" | tee "$OUT/summary.txt"
log "results: $OUT"
exit 0
