#!/usr/bin/env bash
# pass1-run.sh - Pass 1 harness for the Orange Pi 4A llama.cpp tuning work.
#
# This script is designed to be started by the orchestrator as User=david in a
# root-created transient systemd service named exactly "llama-opt-pass1", with
# LLAMA_OPT_CONTAINER=llama-opt-pass1, MemoryMax=2600M, MemoryHigh=2200M,
# OOMScoreAdjust=500 and KillMode=control-group. It refuses to run otherwise.
#
# It never kills anything it does not own, never changes governors, never
# touches swap, network or system services, and never retries a failed point.
#
# Usage:
#   pass1-run.sh [--check] [--max-runtime SEC]
#
#   --check        static/read-only preflight only; no workload is started and
#                  no COMPLETE.json is written.
#   --max-runtime  wall-clock budget for the whole run (default 7200 s). It only
#                  gates the optional blocks; mandatory blocks always run.
#
# Exit codes: 0 complete, 2 guard refusal, 3 partial, 4 aborted (thermal/
#             resource/stop), 5 failed (invalid or ambiguous data), 6 OOM.

set -Eeuo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=pass1-common.sh
source "$SCRIPT_DIR/pass1-common.sh"

# --------------------------------------------------------------- globals ---
export LD_LIBRARY_PATH="$LLAMA_BIN${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

BUDGET_SEC=${PASS1_MAX_RUNTIME_SEC:-7200}
CHECK_MODE=0
PASS1_CHECK_MODE=0

MB_READY=0

usage() {
    cat <<'EOF'
Pass 1 harness for the Orange Pi 4A llama.cpp tuning work.

Usage:
  pass1-run.sh [--check] [--max-runtime SEC]

  --check        read-only preflight only; nothing is executed and no
                 COMPLETE.json is written.
  --max-runtime  wall-clock budget in seconds (default 7200). It only gates
                 optional blocks; mandatory blocks always run.

Exit codes: 0 complete, 2 guard refusal, 3 partial, 4 aborted (thermal/
            resource/stop), 5 failed (invalid or ambiguous data), 6 OOM.
EOF
}

parse_args() {
    while (( $# > 0 )); do
        case "$1" in
            --check)
                CHECK_MODE=1
                PASS1_CHECK_MODE=1
                ;;
            --max-runtime)
                shift
                [[ $# -gt 0 && "$1" =~ ^[0-9]+$ ]] || { printf 'missing/invalid --max-runtime\n' >&2; exit 2; }
                BUDGET_SEC=$1
                ;;
            --max-runtime=*)
                BUDGET_SEC=${1#*=}
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                printf 'unknown argument: %s\n' "$1" >&2
                exit 2
                ;;
        esac
        shift
    done
}

# ------------------------------------------------------------------ plan ---
plan_row() { printf '%s\t%s\t%s\n' "$1" "$2" "$3"; }

emit_plan() {
    local size mode t key spec cfg
    plan_row membench membench:build 1
    plan_row membench membench:smoke 1
    for size in 256 768; do
        for mode in read triad; do
            for t in 1 2 3 4 5 6 7 8; do
                plan_row membench "mb:${mode}:${size}:t${t}" 1
            done
        done
    done
    for key in 1.2b 350m; do
        plan_row "baseline_$key" "lb:${key}:d0" 1
        plan_row "baseline_$key" "lb:${key}:4k" 1
        plan_row "baseline_$key" "lb:${key}:8k" 1
        plan_row "baseline_$key" "lb:${key}:pp512" 1
    done
    for key in 1.2b 350m; do
        for cfg in t4-0xf0-s1 t5-0xf8-s1 t6-0xfc-s1 t7-0xfe-s1 t8-0xff-s1 t6-auto-s0 t6-0xfc-s0; do
            plan_row thread_screen "scr:${key}:${cfg}" 0
        done
    done
    for key in 1.2b 350m; do
        plan_row repack_sanity "rpk:${key}:repack0" 0
        plan_row repack_sanity "rpk:${key}:repack1" 0
    done
}

# ----------------------------------------------------------- read-only -----
check_topology() {
    local n c v
    n=$(nproc)
    say "topology: nproc=$n"
    if [[ "$n" != "8" ]]; then
        set_fatal topology
        return 1
    fi
    for c in 0 1 2 3 4 5 6 7; do
        if [[ ! -r "/sys/devices/system/cpu/cpu$c/online" ]]; then
            set_fatal topology
            say "topology: cpu$c online state unreadable"
            return 1
        fi
        v=$(cat "/sys/devices/system/cpu/cpu$c/online")
        if [[ "$v" != "1" ]]; then
            set_fatal topology
            say "topology: cpu$c is not online"
            return 1
        fi
    done
    return 0
}

check_inputs() {
    local f ok=0
    for f in "$MODEL_BIG" "$MODEL_SMALL" "$LLAMA_BIN/llama-bench" "$HEALTH_SH" \
             "$MB_SRC/membench.c"; do
        if [[ ! -r "$f" ]]; then
            say "input: missing or unreadable: $f"
            ok=1
        fi
    done
    [[ -x /usr/bin/gcc ]] || { say "input: /usr/bin/gcc missing"; ok=1; }
    [[ -d "$LLAMA_DIR/.git" ]] || { say "input: $LLAMA_DIR is not a git checkout"; ok=1; }
    (( ok == 0 )) || { set_fatal input_missing; return 1; }
    return 0
}

# --------------------------------------------------------------- blocks ----
block_start() { # name required
    BLOCK=$1
    BLOCK_REQUIRED=$2
    if [[ -n "${FATAL:-}" ]]; then
        say "block[$BLOCK]: skipped (fatal=$FATAL)"
        return 1
    fi
    say "block[$BLOCK]: begin"
    heartbeat "$BLOCK" "-"
    health_snapshot "$BLOCK:pre"
    log_resources "$BLOCK:pre"
    if ! health_require_units; then
        set_fatal health_unhealthy
        say "block[$BLOCK]: protected unit unhealthy; refusing to start"
        return 1
    fi
    return 0
}

block_end() {
    health_snapshot "$BLOCK:post"
    log_resources "$BLOCK:post"
    say "block[$BLOCK]: end"
}

remaining_budget() {
    if (( BUDGET_SEC <= 0 )); then
        printf -- '-1'
        return 0
    fi
    printf '%s' $(( BUDGET_SEC - ( $(_epoch) - RUN_T0 ) ))
}

can_afford() {
    local rem
    rem=$(remaining_budget)
    if (( rem < 0 )); then
        return 0
    fi
    (( rem >= $1 ))
}

# ------------------------------------------------------------- membench ----
block_membench() {
    local size mode t pid args
    block_start membench 1 || return 0
    mkdir -p "$MB_SRC/build"

    pid="membench:build"
    if point_begin membench "$pid"; then
        P_OUT=$LOG/blocks/membench-build.out.log
        P_ERR=$LOG/blocks/membench-build.err.log
        run_contained "$pid" "$P_OUT" "$P_ERR" \
            /usr/bin/gcc -O3 -pthread -std=c11 -Wall -Wextra \
            -o "$MB_BIN.tmp" "$MB_SRC/membench.c" -lm
        if (( RC != 0 )); then
            record_point membench "$pid" failed "$RC" "$P_STARTED" "$(_ts)" \
                "${P_OUT#"$RUN"/}" "gcc rc=$RC"
            set_fatal build_failed
            say "membench: build failed; see $P_ERR"
            block_end
            return 0
        fi
        if ! mv -f "$MB_BIN.tmp" "$MB_BIN"; then
            record_point membench "$pid" failed "$RC" "$P_STARTED" "$(_ts)" "" "binary install failed"
            set_fatal build_failed
            block_end
            return 0
        fi
        chmod 750 "$MB_BIN"
        record_point membench "$pid" ok 0 "$P_STARTED" "$(_ts)" \
            "${P_OUT#"$RUN"/}" "gcc -O3 ok"
        say "membench: built $MB_BIN"
    fi

    pid="membench:smoke"
    if point_begin membench "$pid"; then
        P_OUT=$RUN/raw/membench/smoke-16MiB-t1.jsonl
        P_ERR=$LOG/blocks/membench-smoke.stderr.log
        run_contained "$pid" "$P_OUT" "$P_ERR" \
            "$MB_BIN" --mode read --size-mib 16 --threads 1 --reps 1 --min-rep-ms 50 --label smoke
        point_finish_membench 1 1
    fi

    if [[ -n "${FATAL:-}" ]]; then
        block_end
        return 0
    fi
    MB_READY=1

    for size in 256 768; do
        for mode in read triad; do
            for t in 1 2 3 4 5 6 7 8; do
                pid="mb:${mode}:${size}:t${t}"
                if ! point_begin membench "$pid"; then
                    block_end
                    return 0
                fi
                P_OUT=$RUN/raw/membench/${mode}-${size}MiB-t${t}.jsonl
                P_ERR=$LOG/blocks/mb-${mode}-${size}-t${t}.stderr.log
                run_contained "$pid" "$P_OUT" "$P_ERR" \
                    "$MB_BIN" --mode "$mode" --size-mib "$size" --threads "$t" \
                    --reps 5 --min-rep-ms 400 --label "$pid"
                point_finish_membench 5 1
                if [[ -n "${FATAL:-}" ]]; then
                    block_end
                    return 0
                fi
            done
        done
    done
    block_end
}

# ---------------------------------------------------------- llama-bench ----
lb_point() { # block key model suffix required shapes extra...
    local block=$1 key=$2 model=$3 suffix=$4 required=$5 shapes=$6
    shift 6
    local pid="lb:${key}:${suffix}"
    if ! point_begin "$block" "$pid"; then
        return 1
    fi
    P_OUT=$RUN/raw/llama-bench/${key}-${suffix}.jsonl
    P_ERR=$RUN/raw/llama-bench/${key}-${suffix}.stderr.jsonl
    run_contained "$pid" "$P_OUT" "$P_ERR" \
        "$LLAMA_BIN/llama-bench" -m "$model" "$@" \
        -ctk f16 -ctv f16 --repack 1 -lm auto -fa auto \
        -r 5 -o jsonl -oe jsonl
    point_finish_llama "$shapes" "$required"
    return 0
}

block_baseline() { # key model
    local block="baseline_$1" key=$1 model=$2
    block_start "$block" 1 || return 0

    # depth points: generation only, so n_ctx = 0 + 512 + depth
    lb_point "$block" "$key" "$model" d0     1 "0:512:0"    -p 0 -n 512 -d 0    -t 6 || true
    if [[ -n "${FATAL:-}" ]]; then block_end; return 0; fi

    lb_point "$block" "$key" "$model" 4k     1 "0:512:3584" -p 0 -n 512 -d 3584 -t 6 || true
    if [[ -n "${FATAL:-}" ]]; then block_end; return 0; fi

    lb_point "$block" "$key" "$model" 8k     1 "0:512:7680" -p 0 -n 512 -d 7680 -t 6 || true
    if [[ -n "${FATAL:-}" ]]; then block_end; return 0; fi

    # prompt-only baseline stays separate: n_ctx = 512 + 0 + 0
    lb_point "$block" "$key" "$model" pp512  1 "512:0:0"    -p 512 -n 0 -d 0    -t 6 || true
    block_end
}

# ------------------------------------------------------------ screening ----
screen_cfg() { # name -> "mask threads strict"
    case "$1" in
        t4-0xf0-s1) printf '0xf0 4 1' ;;
        t5-0xf8-s1) printf '0xf8 5 1' ;;
        t6-0xfc-s1) printf '0xfc 6 1' ;;
        t7-0xfe-s1) printf '0xfe 7 1' ;;
        t8-0xff-s1) printf '0xff 8 1' ;;
        t6-auto-s0) printf -- '- 6 0' ;;
        t6-0xfc-s0) printf '0xfc 6 0' ;;
        *) return 1 ;;
    esac
}

block_screen() {
    local key model cfg mask threads strict pid
    local -a cfg_list=(t4-0xf0-s1 t5-0xf8-s1 t6-0xfc-s1 t7-0xfe-s1 t8-0xff-s1 t6-auto-s0 t6-0xfc-s0)
    block_start thread_screen 0 || return 0

    if ! can_afford "$BUDGET_SCREEN_SEC"; then
        say "block[thread_screen]: skipped, remaining budget $(remaining_budget)s < ${BUDGET_SCREEN_SEC}s"
        for key in 1.2b 350m; do
            for cfg in "${cfg_list[@]}"; do
                record_point thread_screen "scr:${key}:${cfg}" skipped "" "$(_ts)" "$(_ts)" "" "insufficient_time"
            done
        done
        block_end
        return 0
    fi

    for key in 1.2b 350m; do
        if [[ "$key" == "1.2b" ]]; then model=$MODEL_BIG; else model=$MODEL_SMALL; fi
        for cfg in "${cfg_list[@]}"; do
            read -r mask threads strict <<<"$(screen_cfg "$cfg")"
            pid="scr:${key}:${cfg}"
            if ! point_begin thread_screen "$pid"; then
                block_end
                return 0
            fi
            P_OUT=$RUN/raw/llama-bench/screen-${key}-${cfg}.jsonl
            P_ERR=$RUN/raw/llama-bench/screen-${key}-${cfg}.stderr.jsonl
            local -a extra=(-p 128 -n 128 -d 0 -t "$threads")
            if [[ "$mask" != "-" ]]; then
                extra+=(-C "$mask")
            fi
            extra+=(--cpu-strict "$strict")
            run_contained "$pid" "$P_OUT" "$P_ERR" \
                "$LLAMA_BIN/llama-bench" -m "$model" "${extra[@]}" \
                -ctk f16 -ctv f16 --repack 1 -lm auto -fa auto \
                -r 3 -o jsonl -oe jsonl
            point_finish_llama "128:0:0,0:128:0" 0
            if [[ -n "${FATAL:-}" ]]; then
                block_end
                return 0
            fi
        done
    done
    block_end
}

# --------------------------------------------------------------- repack ----
block_repack() {
    local key model r pid
    block_start repack_sanity 0 || return 0

    if ! can_afford "$BUDGET_REPACK_SEC"; then
        say "block[repack_sanity]: skipped, remaining budget $(remaining_budget)s < ${BUDGET_REPACK_SEC}s"
        for key in 1.2b 350m; do
            for r in 0 1; do
                record_point repack_sanity "rpk:${key}:repack${r}" skipped "" "$(_ts)" "$(_ts)" "" "insufficient_time"
            done
        done
        block_end
        return 0
    fi

    for key in 1.2b 350m; do
        if [[ "$key" == "1.2b" ]]; then model=$MODEL_BIG; else model=$MODEL_SMALL; fi
        for r in 0 1; do
            pid="rpk:${key}:repack${r}"
            if ! point_begin repack_sanity "$pid"; then
                block_end
                return 0
            fi
            P_OUT=$RUN/raw/llama-bench/repack-${key}-${r}.jsonl
            P_ERR=$RUN/raw/llama-bench/repack-${key}-${r}.stderr.jsonl
            run_contained "$pid" "$P_OUT" "$P_ERR" \
                "$LLAMA_BIN/llama-bench" -m "$model" -p 512 -n 128 -d 0 -t 6 \
                -ctk f16 -ctv f16 --repack "$r" -lm auto -fa auto \
                -r 3 -o jsonl -oe jsonl
            point_finish_llama "512:0:0,0:128:0" 0
            if [[ -n "${FATAL:-}" ]]; then
                block_end
                return 0
            fi
        done
    done
    block_end
}

# -------------------------------------------------------------- preflight --
run_preflight() {
    BLOCK=preflight
    say "block[preflight]: begin"
    heartbeat preflight "-"
    health_snapshot "preflight:pre"
    log_resources "preflight:pre"

    if ! check_topology; then
        say "preflight: unexpected CPU topology"
    fi
    if ! check_inputs; then
        say "preflight: missing inputs"
    fi
    if ! health_require_units; then
        set_fatal health_unhealthy
        say "preflight: protected units are not all active"
    fi
    if ! resource_gate preflight; then
        say "preflight: resource gate failed (${FATAL})"
    fi
    capture_inventory before
    log_resources "preflight:post"
}

# ------------------------------------------------------------------ main ---
main() {
    parse_args "$@"
    mkdir -p "$WORK/results" "$WORK/logs" "$WORK/state" "$WORK/bin" "$MB_SRC"

    RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)-$$
    RUN=$RESULTS_ROOT/$RUN_ID
    LOG=$LOGS_ROOT/$RUN_ID
    STATE_RUN=$STATE_ROOT/$RUN_ID
    RUN_STARTED=$(_ts)

    if [[ "$CHECK_MODE" == 1 ]]; then
        say "check mode: read-only preflight, no workload, no completion marker"
        init_thermal || say "check: cpu thermal zones unreadable (a real run would refuse)"
        check_topology || true
        check_inputs || true
        health_require_units || say "check: protected units not all active"
        local mavail
        if mavail=$(mem_avail_mb); then
            say "check: MemAvailable=${mavail}M (floor ${MIN_MEM_AVAIL_MB}M)"
        else
            say "check: MemAvailable unreadable"
        fi
        if disk_ok; then say "check: disk/inode headroom ok"; else say "check: disk/inode headroom below floor"; fi
        if [[ -z "$(foreign_load_pids)" ]]; then
            say "check: no foreign heavy processes"
        else
            say "check: foreign heavy processes present:"
            foreign_load_pids | while read -r p c; do say "  pid=$p comm=$c"; done
        fi
        say "check: planned points (block, point, required):"
        emit_plan | sed 's/^/  /' >&2
        say "check: done"
        exit 0
    fi

    guard_identity
    acquire_lock
    if ! init_thermal; then
        rm -f "$LOCK_FILE.owner"
        die_guard "cpul/cpub thermal zones unreadable; temperature is mandatory"
    fi

    mkdir -p "$RUN/raw/membench" "$RUN/raw/llama-bench" "$LOG/blocks" "$STATE_RUN"
    chmod 700 "$RUN" "$LOG" "$STATE_RUN" 2>/dev/null || true
    RUN_LOG=$LOG/run.log
    REAL_RUN=1
    RUN_T0=$(_epoch)

    {
        printf 'ts\ttag\tcpu_l_mc\tcpu_b_mc\tmax_mc\tmem_avail_mb\tswap_used_kb\tcg_current_mb\tcg_max_mb\tgov_p0\tfreq_p0\tgov_p4_freq_p4\n'
    } >"$LOG/resources.tsv"
    {
        printf 'ts\tpoint\trc\tpid\tpgid\tstarttime\temergency\toom\ttemp_max_mc\tcmd\n'
    } >"$RUN/commands.tsv"

    trap 'on_exit' EXIT
    trap 'on_signal INT' INT
    trap 'on_signal TERM' TERM
    trap 'on_error $? $LINENO' ERR

    say "pass1 start run_id=$RUN_ID budget=${BUDGET_SEC}s"
    say "patched: no retries, no governor writes, ownership-checked signals only"

    emit_plan >"$RUN/plan.tsv"
    : >"$RUN/manifest.tsv"

    run_preflight

    if [[ -z "${FATAL:-}" ]]; then block_membench; fi
    if [[ -z "${FATAL:-}" ]]; then block_baseline 1.2b "$MODEL_BIG"; fi
    if [[ -z "${FATAL:-}" ]]; then block_baseline 350m "$MODEL_SMALL"; fi
    if [[ -z "${FATAL:-}" ]]; then block_screen; fi
    if [[ -z "${FATAL:-}" ]]; then block_repack; fi

    say "pass1 body done (fatal=${FATAL:-none})"
    finalize
    exit "$FINAL_EXIT_CODE"
}

main "$@"
