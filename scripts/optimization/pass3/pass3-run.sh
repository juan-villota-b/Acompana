#!/usr/bin/env bash
# pass3-run.sh - Pass 3: combine Pass 2 wins + GQA flash-attn kernel experiment.
#
# Same contained helpers and rules as Pass 1/2. Control = noomp build, F16 KV
# (the Pass 2 winner with no quality risk). Variants:
#   noomp_q4     noomp build, KV q4_0 (+FA on)
#   fagqa        fa-gqa build (noomp + GQA decode kernel), F16 KV
# The fa-gqa build is the noomp build plus the kernel, so ctl (noomp, FA on)
# vs fagqa isolates the kernel. The production anchor is already in Pass 2.
#
# Points: generation-only, n_gen 64, r 2. d0 and exact 8K (8128 + 64).
#
# Launch:
#   systemd-run --unit=llama-opt-pass3 --uid=david --gid=david \
#     --property=TasksMax=256 --property=MemorySwapMax=0 \
#     --property=MemoryMax=2600M --property=MemoryHigh=2200M \
#     --property=OOMScoreAdjust=500 --property=KillMode=control-group \
#     --property=RuntimeMaxSec=14400 \
#     --setenv=LLAMA_OPT_CONTAINER=llama-opt-pass3 \
#     --working-directory=/home/david/llama-opt \
#     /home/david/llama-opt/scripts/pass3-run.sh
set -Eeuo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=pass1-common.sh
source "$SCRIPT_DIR/pass1-common.sh"

SERVICE_NAME=llama-opt-pass3
RESULTS_ROOT=$WORK/results/pass3
LOGS_ROOT=$WORK/logs/pass3
STATE_ROOT=$WORK/state/pass3
STOP_FILE=$STATE_MAIN/pass3.stop
SUMMARY_MD=$WORK/results/pass3-summary.md
THERM_RESUME_MC=60000
COOLDOWN_MAX_SEC=900

PROD_BIN=$LLAMA_DIR/build/bin
NOOMP_BIN=$WORK/builds/noomp/bin
FAGQA_BIN=$WORK/builds/fa-gqa/bin

BUDGET_SEC=${PASS3_MAX_RUNTIME_SEC:-12600}
CHECK_MODE=0
PASS1_CHECK_MODE=0
REPS=2
NGEN=64
D8K=$(( 8192 - NGEN ))

# id | bin_dir | env | extra args
matrix() {
    cat <<EOF
ctl|$NOOMP_BIN|-|-t 6 -fa on -ctk f16 -ctv f16
noomp_q4|$NOOMP_BIN|-|-t 6 -fa on -ctk q4_0 -ctv q4_0
fagqa|$FAGQA_BIN|-|-t 6 -fa on -ctk f16 -ctv f16
EOF
}

# KV quantization is neutral at d0 (Pass 2), so noomp_q4 runs only at 8K.
skip_variant() { [[ "$1" == noomp_q4 && "$2" == 0 ]]; }

row_field() { matrix | awk -F'|' -v k="$1" -v f="$2" '$1==k{print $f}'; }

targets() {
    printf '1.2b %s\n' "$D8K"
    printf '350m %s\n' "$D8K"
    printf '1.2b 0\n'
    printf '350m 0\n'
}

plan_points() {
    local key depth id
    while read -r key depth; do
        while IFS='|' read -r id _ _ _; do
            [[ "$id" == ctl ]] && continue
            skip_variant "$id" "$depth" && continue
            printf 'p3\t%s:ctl:d%s:for-%s\t1\n' "$key" "$depth" "$id"
            printf 'p3\t%s:%s:d%s\t1\n' "$key" "$id" "$depth"
        done < <(matrix)
    done < <(targets)
}

run_point() { # key model id depth label
    local key=$1 model=$2 id=$3 depth=$4 label=$5 bin envs args pid
    bin=$(row_field "$id" 2)
    envs=$(row_field "$id" 3)
    args=$(row_field "$id" 4)
    pid="$key:$label"
    point_begin p3 "$pid" || return 0
    P_OUT=$RUN/raw/${key}-${label//:/_}.jsonl
    P_ERR=$RUN/raw/${key}-${label//:/_}.stderr.jsonl
    export LD_LIBRARY_PATH="$bin"
    unset GGML_FA_GQA_DISABLE
    if [[ "$envs" != "-" ]]; then export "$envs"; fi
    # shellcheck disable=SC2086
    run_contained "$pid" "$P_OUT" "$P_ERR" \
        "$bin/llama-bench" -m "$model" -p 0 -n "$NGEN" -d "$depth" $args \
        --repack 1 -lm auto -r "$REPS" -o jsonl -oe jsonl
    unset GGML_FA_GQA_DISABLE
    point_finish_llama "0:${NGEN}:${depth}" 1
}

remaining_budget_p3() { printf '%s' $(( BUDGET_SEC - ( $(_epoch) - RUN_T0 ) )); }
generate_summary() { say "pass3: summary is produced off-board from raw JSONL"; }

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
        for b in "$PROD_BIN" "$NOOMP_BIN" "$FAGQA_BIN"; do
            if [[ -x "$b/llama-bench" ]]; then say "check: $b ok"; else say "check: $b MISSING"; fi
        done
        say "check: $(plan_points | wc -l) planned points"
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
    BLOCK=p3
    health_require_units || set_fatal health_unhealthy

    local key model depth id vbin
    while read -r key depth; do
        [[ -z "${FATAL:-}" ]] || break
        if [[ $key == 1.2b ]]; then model=$MODEL_BIG; else model=$MODEL_SMALL; fi
        while IFS='|' read -r id vbin _ _; do
            [[ "$id" == ctl ]] && continue
            skip_variant "$id" "$depth" && continue
            [[ -z "${FATAL:-}" ]] || break
            if (( $(remaining_budget_p3) < 0 )); then set_fatal time_budget; break; fi
            if [[ ! -x "$vbin/llama-bench" ]]; then
                record_point p3 "$key:ctl:d${depth}:for-${id}" skipped "" "$(_ts)" "$(_ts)" "" "variant binary missing"
                record_point p3 "$key:${id}:d${depth}" skipped "" "$(_ts)" "$(_ts)" "" "binary missing: $vbin"
                continue
            fi
            run_point "$key" "$model" ctl "$depth" "ctl:d${depth}:for-${id}" || true
            [[ -z "${FATAL:-}" ]] || break
            run_point "$key" "$model" "$id" "$depth" "${id}:d${depth}" || true
            log_resources "after:$key:$id:d$depth"
        done < <(matrix)
    done < <(targets)
    say "pass3 body done (fatal=${FATAL:-none})"
    finalize
    exit "$FINAL_EXIT_CODE"
}

main "$@"
