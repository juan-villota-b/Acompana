#!/usr/bin/env bash
# pass2-run.sh - Pass 2 runtime/build A/B at short and exact 8K context.
#
# Reuses the Pass 1 contained helpers (pass1-common.sh): identity guard, flock,
# setsid + PID/PGID/starttime ownership, thermal/memory/disk/foreign-load gates,
# strict JSONL validation, no retries, fail-stop on any non-ok point.
#
# Launch (root creates the unit; workload runs as david):
#   systemd-run --unit=llama-opt-pass2 --uid=david --gid=david \
#     --property=TasksMax=256 --property=MemorySwapMax=0 \
#     --property=MemoryMax=2600M --property=MemoryHigh=2200M \
#     --property=OOMScoreAdjust=500 --property=KillMode=control-group \
#     --property=RuntimeMaxSec=14400 \
#     --setenv=LLAMA_OPT_CONTAINER=llama-opt-pass2 \
#     --working-directory=/home/david/llama-opt \
#     /home/david/llama-opt/scripts/pass2-run.sh
#
# Points: generation-only, n_gen=NGEN (default 64), r=REPS (default 2).
#   d0 : n_ctx = 0 + NGEN + 0
#   8K : n_ctx = 0 + NGEN + (8192 - NGEN) = 8192 (exact)
# Pass 2b covers what Pass 2 did not reach: 1.2B at 8K and the 350M.
#
# Thermal fairness: the board throttles near 80 C. Every variant runs right
# after a control run of the production configuration at the same depth
# (control, variant), with cooldown to < 60 C before every point, so drift
# affects both arms of each pair equally.
set -Eeuo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=pass1-common.sh
source "$SCRIPT_DIR/pass1-common.sh"

# ------------------------------------------------------- pass 2 overrides ---
SERVICE_NAME=llama-opt-pass2
RESULTS_ROOT=$WORK/results/pass2
LOGS_ROOT=$WORK/logs/pass2
STATE_ROOT=$WORK/state/pass2
STOP_FILE=$STATE_MAIN/pass2.stop
SUMMARY_MD=$WORK/results/pass2-summary.md
THERM_RESUME_MC=60000
COOLDOWN_MAX_SEC=900

PROD_BIN=$LLAMA_DIR/build/bin
NOOMP_BIN=$WORK/builds/noomp/bin

BUDGET_SEC=${PASS2_MAX_RUNTIME_SEC:-12600}
CHECK_MODE=0
PASS1_CHECK_MODE=0
REPS=${PASS2_REPS:-2}
NGEN=${PASS2_NGEN:-64}
# 8K depth is chosen so n_ctx = 0 + NGEN + depth = 8192 exactly.
D8K=$(( 8192 - NGEN ))

# id | bin_dir | extra llama-bench args
# Pass 2b: t8 at 8K is excluded (crossed 85 C in Pass 2). combo = both wins.
matrix() {
    cat <<EOF
ctl|$PROD_BIN|-t 6 -fa auto -ctk f16 -ctv f16
t6s|$PROD_BIN|-t 6 -C 0xfc --cpu-strict 1 -fa auto -ctk f16 -ctv f16
kvq8|$PROD_BIN|-t 6 -fa on -ctk q8_0 -ctv q8_0
kvq4|$PROD_BIN|-t 6 -fa on -ctk q4_0 -ctv q4_0
noomp|$NOOMP_BIN|-t 6 -fa auto -ctk f16 -ctv f16
combo|$NOOMP_BIN|-t 6 -C 0xfc --cpu-strict 1 -fa auto -ctk f16 -ctv f16
EOF
}

row_field() { matrix | awk -F'|' -v k="$1" -v f="$2" '$1==k{print $f}'; }

# key:depth pairs to run. The 1.2B d0 matrix was completed in Pass 2.
targets() {
    printf '1.2b %s\n' "$D8K"
    printf '350m 0\n'
    printf '350m %s\n' "$D8K"
}

plan_points() {
    local key depth id
    while read -r key depth; do
        while IFS='|' read -r id _ _; do
            [[ "$id" == ctl ]] && continue
            printf 'p2\t%s:ctl:d%s:for-%s\t1\n' "$key" "$depth" "$id"
            printf 'p2\t%s:%s:d%s\t1\n' "$key" "$id" "$depth"
        done < <(matrix)
    done < <(targets)
}

run_point() { # key model id depth label
    local key=$1 model=$2 id=$3 depth=$4 label=$5 bin args pid
    bin=$(row_field "$id" 2)
    args=$(row_field "$id" 3)
    pid="$key:$label"
    point_begin p2 "$pid" || return 0
    P_OUT=$RUN/raw/${key}-${label//:/_}.jsonl
    P_ERR=$RUN/raw/${key}-${label//:/_}.stderr.jsonl
    export LD_LIBRARY_PATH="$bin"
    # shellcheck disable=SC2086
    run_contained "$pid" "$P_OUT" "$P_ERR" \
        "$bin/llama-bench" -m "$model" -p 0 -n "$NGEN" -d "$depth" $args \
        --repack 1 -lm auto -r "$REPS" -o jsonl -oe jsonl
    point_finish_llama "0:${NGEN}:${depth}" 1
}

remaining_budget_p2() { printf '%s' $(( BUDGET_SEC - ( $(_epoch) - RUN_T0 ) )); }

# pass1-report.py is Pass-1 specific; Pass 2 keeps raw JSONL + manifest only.
generate_summary() { say "pass2: summary is produced off-board from raw JSONL"; }

main() {
    while (( $# > 0 )); do
        case "$1" in
            --check) CHECK_MODE=1; PASS1_CHECK_MODE=1 ;;
            *) printf 'unknown argument: %s\n' "$1" >&2; exit 2 ;;
        esac
        shift
    done
    mkdir -p "$WORK/results" "$WORK/logs" "$WORK/state"
    RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)-$$
    RUN=$RESULTS_ROOT/$RUN_ID
    LOG=$LOGS_ROOT/$RUN_ID
    STATE_RUN=$STATE_ROOT/$RUN_ID
    RUN_STARTED=$(_ts)

    if [[ "$CHECK_MODE" == 1 ]]; then
        init_thermal || say "check: thermal unreadable"
        local b
        for b in "$PROD_BIN" "$NOOMP_BIN"; do
            if [[ -x "$b/llama-bench" ]]; then say "check: $b ok"; else say "check: $b MISSING"; fi
        done
        say "check: $(plan_points | wc -l) planned points"
        plan_points | head -4 >&2
        exit 0
    fi

    guard_identity
    acquire_lock
    init_thermal || die_guard "thermal zones unreadable"
    mkdir -p "$RUN/raw" "$LOG/blocks" "$STATE_RUN"
    RUN_LOG=$LOG/run.log
    REAL_RUN=1
    RUN_T0=$(_epoch)
    printf 'ts\ttag\tcpu_l_mc\tcpu_b_mc\tmax_mc\tmem_avail_mb\tswap_used_kb\tcg_current_mb\tcg_max_mb\tgov_p0\tfreq_p0\tgov_p4_freq_p4\n' >"$LOG/resources.tsv"
    printf 'ts\tpoint\trc\tpid\tpgid\tstarttime\temergency\toom\ttemp_max_mc\tcmd\n' >"$RUN/commands.tsv"
    trap 'on_exit' EXIT
    trap 'on_signal INT' INT
    trap 'on_signal TERM' TERM
    trap 'on_error $? $LINENO' ERR

    plan_points >"$RUN/plan.tsv"
    : >"$RUN/manifest.tsv"
    capture_inventory before

    BLOCK=p2
    health_require_units || set_fatal health_unhealthy

    local key model depth id vbin
    while read -r key depth; do
        [[ -z "${FATAL:-}" ]] || break
        if [[ $key == 1.2b ]]; then model=$MODEL_BIG; else model=$MODEL_SMALL; fi
        while IFS='|' read -r id vbin _; do
            [[ "$id" == ctl ]] && continue
            [[ -z "${FATAL:-}" ]] || break
            if (( $(remaining_budget_p2) < 0 )); then set_fatal time_budget; break; fi
            if [[ ! -x "$vbin/llama-bench" ]]; then
                record_point p2 "$key:ctl:d${depth}:for-${id}" skipped "" "$(_ts)" "$(_ts)" "" "variant binary missing"
                record_point p2 "$key:${id}:d${depth}" skipped "" "$(_ts)" "$(_ts)" "" "binary missing: $vbin"
                say "variant $id skipped: $vbin/llama-bench missing"
                continue
            fi
            run_point "$key" "$model" ctl "$depth" "ctl:d${depth}:for-${id}" || true
            [[ -z "${FATAL:-}" ]] || break
            run_point "$key" "$model" "$id" "$depth" "${id}:d${depth}" || true
            log_resources "after:$key:$id:d$depth"
        done < <(matrix)
    done < <(targets)
    say "pass2 body done (fatal=${FATAL:-none})"
    finalize
    exit "$FINAL_EXIT_CODE"
}

main "$@"
