#!/usr/bin/env bash
# quality-run.sh - contained quality gate for candidate configurations.
#
# For each candidate: start ONE llama-server on 127.0.0.1:18080 (never 8080),
# wait for /health, run the 10-question QA (~/qa_bench.py) and the long-context
# needle probe (longctx_check.py, 4K/8K x depth 10/50/90), stop the server by
# its verified PGID, cool down, next candidate.
#
# Launch:
#   systemd-run --unit=llama-opt-quality --uid=david --gid=david \
#     --property=TasksMax=256 --property=MemorySwapMax=0 \
#     --property=MemoryMax=2600M --property=MemoryHigh=2200M \
#     --property=OOMScoreAdjust=500 --property=KillMode=control-group \
#     --property=RuntimeMaxSec=14400 \
#     --setenv=LLAMA_OPT_CONTAINER=llama-opt-quality \
#     --working-directory=/home/david/llama-opt \
#     /home/david/llama-opt/scripts/quality-run.sh
set -Eeuo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=pass1-common.sh
source "$SCRIPT_DIR/pass1-common.sh"

SERVICE_NAME=llama-opt-quality
RESULTS_ROOT=$WORK/results/quality
LOGS_ROOT=$WORK/logs/quality
STATE_ROOT=$WORK/state/quality
STOP_FILE=$STATE_MAIN/quality.stop
SUMMARY_MD=$WORK/results/quality-summary.md
THERM_RESUME_MC=62000
COOLDOWN_MAX_SEC=900

PORT=18080
NOOMP_BIN=$WORK/builds/noomp/bin
FAGQA_BIN=$WORK/builds/fa-gqa/bin
QAD=$WORK/quant/models/official
QA=/home/david/qa_bench.py
LONGCTX=$WORK/quant/tools/longctx_check.py
CORPUS=$WORK/quant/corpus/pg1342.txt

# id | bin | model | kv args
candidates() {
    cat <<EOF
1.2b-f16|$NOOMP_BIN|$MODEL_BIG|-ctk f16 -ctv f16
1.2b-q4kv|$NOOMP_BIN|$MODEL_BIG|-ctk q4_0 -ctv q4_0
1.2b-fagqa|$FAGQA_BIN|$MODEL_BIG|-ctk f16 -ctv f16
1.2b-qad-q4kv|$FAGQA_BIN|$QAD/LFM2.5-1.2B-Instruct-QAD-Q4_0.gguf|-ctk q4_0 -ctv q4_0
350m-f16|$NOOMP_BIN|$MODEL_SMALL|-ctk f16 -ctv f16
350m-q4kv|$NOOMP_BIN|$MODEL_SMALL|-ctk q4_0 -ctv q4_0
350m-qad-q4kv|$FAGQA_BIN|$QAD/LFM2.5-350M-QAD-Q4_0.gguf|-ctk q4_0 -ctv q4_0
EOF
}

# Optional resume support: QUALITY_ONLY=id1,id2 restricts the candidate set, and
# QUALITY_CONTEXTS / QUALITY_POSITIONS narrow the needle matrix so a second pass
# does not repeat probes already answered by the first one.
QUALITY_ONLY=${QUALITY_ONLY:-}
LONGCTX_CONTEXTS=${QUALITY_CONTEXTS:-4096 8192}
LONGCTX_POSITIONS=${QUALITY_POSITIONS:-10 50 90}

selected_candidates() {
    local id bin model kv
    while IFS='|' read -r id bin model kv; do
        [[ -n "$id" ]] || continue
        if [[ -n "$QUALITY_ONLY" && ",$QUALITY_ONLY," != *",$id,"* ]]; then continue; fi
        printf '%s|%s|%s|%s\n' "$id" "$bin" "$model" "$kv"
    done < <(candidates)
}

port_free() { ! (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null; }

wait_health() { # seconds
    local i
    for (( i = 0; i < $1; i++ )); do
        if curl -sf --max-time 2 "http://127.0.0.1:$PORT/health" 2>/dev/null | grep -q '"ok"'; then return 0; fi
        [[ -n "${SRV_PID:-}" ]] && ! kill -0 "$SRV_PID" 2>/dev/null && return 1
        sleep 2
    done
    return 1
}

# Server ownership reuses the Pass 1 PGID model, but the server must outlive a
# single run_contained call, so it is launched with setsid directly here.
start_server() { # id bin model kvargs
    local id=$1 bin=$2 model=$3 kv=$4
    port_free || { say "port $PORT busy; refusing"; set_fatal port_busy; return 1; }
    local pidfile=$STATE_RUN/server.pid
    rm -f "$pidfile"
    # shellcheck disable=SC2086
    LD_LIBRARY_PATH="$bin" setsid --fork bash -c '
        f=$1; shift
        s=$(cat /proc/$$/stat); s=${s##*\)}; set -- "$@"; read -r -a a <<<"$s"
        printf "%d %s\n" "$$" "${a[19]}" > "$f"
        exec "$@"' _ "$pidfile" \
        "$bin/llama-server" -m "$model" --host 127.0.0.1 --port "$PORT" \
        -c 9216 -t 6 -tb 6 -np 1 -fa on $kv --jinja --no-webui \
        >"$LOG/server-$id.log" 2>&1
    local i
    for (( i = 0; i < 100; i++ )); do [[ -s "$pidfile" ]] && break; sleep 0.05; done
    [[ -s "$pidfile" ]] || { say "server $id did not record identity"; set_fatal harness_error; return 1; }
    read -r SRV_PID SRV_START <"$pidfile"
    CUR_PID=$SRV_PID; CUR_START=$SRV_START; CUR_PGID=$SRV_PID
    for (( i = 0; i < 40; i++ )); do verify_owned && break; sleep 0.05; done
    verify_owned || { say "server $id identity not verifiable"; set_fatal harness_error; return 1; }
    say "server $id pid=$SRV_PID"
    if ! wait_health 120; then
        say "server $id failed health; see server-$id.log"
        terminate_owned "health failed" || true
        CUR_PID=""; SRV_PID=""
        set_fatal server_failed
        return 1
    fi
    return 0
}

stop_server() {
    [[ -n "${CUR_PID:-}" ]] || return 0
    terminate_owned "candidate done" || true
    CUR_PID=""; CUR_START=""; CUR_PGID=""; SRV_PID=""
}

thermal_watch_ok() {
    local t
    t=$(temps_max_mc) || { set_fatal thermal_unreadable; return 1; }
    if (( t >= THERM_EMERG_MC )); then set_fatal thermal_emergency; return 1; fi
    return 0
}

run_candidate() { # id bin model kv
    local id=$1 bin=$2 model=$3 kv=$4 qrc lrc
    [[ -r "$model" ]] || { record_point q "$id" skipped "" "$(_ts)" "$(_ts)" "" "model missing: $model"; return 0; }
    [[ -x "$bin/llama-server" ]] || { record_point q "$id" skipped "" "$(_ts)" "$(_ts)" "" "server missing: $bin"; return 0; }
    point_begin q "$id" || return 0
    start_server "$id" "$bin" "$model" "$kv" || { record_point q "$id" failed "" "$P_STARTED" "$(_ts)" "" "server start"; return 0; }

    say "qa $id"
    timeout 1800 python3 "$QA" --url "http://127.0.0.1:$PORT" --model "$id" \
        --outdir "$RUN/qa" >"$LOG/qa-$id.log" 2>&1 && qrc=0 || qrc=$?
    thermal_watch_ok || { stop_server; record_point q "$id" aborted "$qrc" "$P_STARTED" "$(_ts)" "" "thermal after qa"; return 0; }

    say "longctx $id"
    LLAMA_OPT_BASE_URL="http://127.0.0.1:$PORT" timeout 3600 python3 "$LONGCTX" \
        --model "$id" --corpus "$CORPUS" --contexts $LONGCTX_CONTEXTS --positions $LONGCTX_POSITIONS \
        --out "$RUN/longctx" >"$LOG/longctx-$id.log" 2>&1 && lrc=0 || lrc=$?

    stop_server
    # longctx exit 1 means "some probe failed" - that is a result, not a harness error.
    if (( qrc > 1 || lrc > 1 )); then
        record_point q "$id" failed "$qrc/$lrc" "$P_STARTED" "$(_ts)" "" "harness error qa=$qrc longctx=$lrc"
        set_fatal harness_error
    else
        record_point q "$id" ok "$qrc/$lrc" "$P_STARTED" "$(_ts)" "" "qa_rc=$qrc longctx_rc=$lrc"
    fi
    log_resources "after:$id"
}

generate_summary() { say "quality: summary is produced off-board"; }

main() {
    mkdir -p "$WORK/results" "$WORK/logs" "$WORK/state"
    RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)-$$
    RUN=$RESULTS_ROOT/$RUN_ID
    LOG=$LOGS_ROOT/$RUN_ID
    STATE_RUN=$STATE_ROOT/$RUN_ID
    RUN_STARTED=$(_ts)
    guard_identity
    acquire_lock
    init_thermal || die_guard "thermal zones unreadable"
    mkdir -p "$RUN/qa" "$RUN/longctx" "$LOG" "$STATE_RUN"
    RUN_LOG=$LOG/run.log
    REAL_RUN=1
    RUN_T0=$(_epoch)
    printf 'ts\ttag\tcpu_l_mc\tcpu_b_mc\tmax_mc\tmem_avail_mb\tswap_used_kb\tcg_current_mb\tcg_max_mb\tgov_p0\tfreq_p0\tgov_p4_freq_p4\n' >"$LOG/resources.tsv"
    printf 'ts\tpoint\trc\tpid\tpgid\tstarttime\temergency\toom\ttemp_max_mc\tcmd\n' >"$RUN/commands.tsv"
    trap 'on_exit' EXIT
    trap 'on_signal INT' INT
    trap 'on_signal TERM' TERM
    trap 'on_error $? $LINENO' ERR
    selected_candidates | awk -F'|' '{printf "q\t%s\t1\n", $1}' >"$RUN/plan.tsv"
    : >"$RUN/manifest.tsv"
    capture_inventory before
    BLOCK=quality
    health_require_units || set_fatal health_unhealthy
    [[ -r "$CORPUS" ]] || { say "corpus missing: $CORPUS"; set_fatal input_missing; }

    local id bin model kv
    while IFS='|' read -r id bin model kv; do
        [[ -z "${FATAL:-}" ]] || break
        run_candidate "$id" "$bin" "$model" "$kv" || true
    done < <(selected_candidates)
    say "quality body done (fatal=${FATAL:-none})"
    finalize
    exit "$FINAL_EXIT_CODE"
}

main "$@"
