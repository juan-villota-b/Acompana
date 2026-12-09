#!/usr/bin/env bash
# pass1-common.sh - shared, side-effect-free helpers for the Pass 1 harness.
#
# Sourced by pass1-run.sh. Nothing here starts heavy work by itself; the only
# functions that execute workloads are run_contained() and its callers.
#
# Invariants enforced here:
#   * refuse to run outside the dedicated transient systemd service
#   * one runner at a time via a non-blocking flock
#   * every workload is a session leader whose PID, PGID and starttime are
#     recorded; signals are only ever sent to that verified negative PGID
#   * temperature is read-only and fail-closed; governors are never written
#   * no pkill / killall / systemctl mutation / reboot / drop_caches / swapoff
#     / network edits anywhere in this file

set -Eeuo pipefail
export LC_ALL=C
export TZ=UTC
export CCACHE_DISABLE=1
export PATH=/usr/local/bin:/usr/bin:/bin

# ---------------------------------------------------------------- layout ---
WORK=${LLAMA_OPT_WORK:-/home/david/llama-opt}
SCRIPTS_DIR=$WORK/scripts
MB_SRC=$WORK/membench-src
MB_BIN=$MB_SRC/build/membench
LLAMA_DIR=${LLAMA_OPT_LLAMA_DIR:-/home/david/llama.cpp}
LLAMA_BIN=$LLAMA_DIR/build/bin
MODEL_DIR=${LLAMA_OPT_MODEL_DIR:-/home/david/models}
MODEL_BIG=$MODEL_DIR/LFM2.5-1.2B-Instruct-Q4_0.gguf
MODEL_SMALL=$MODEL_DIR/LFM2.5-350M-Q4_0.gguf

RESULTS_ROOT=$WORK/results/pass1
LOGS_ROOT=$WORK/logs/pass1
STATE_ROOT=$WORK/state/pass1
STATE_MAIN=$WORK/state
LOCK_FILE=$STATE_MAIN/runner.lock
STOP_FILE=$STATE_MAIN/pass1.stop
SUMMARY_MD=$WORK/results/pass1-summary.md
HEALTH_SH=$WORK/bin/protected_health.sh

SERVICE_NAME=llama-opt-pass1
ENV_KEY=LLAMA_OPT_CONTAINER

# ------------------------------------------------------------ thresholds ---
THERM_ABORT_MC=80000        # >= 80 C : no new work, stop Pass 1
THERM_RESUME_MC=65000       # <  65 C : required before a cooldown continuation
THERM_EMERG_MC=85000        # >= 85 C : terminate only the owned process group
MIN_MEM_AVAIL_MB=1024
MIN_CG_HEADROOM_MB=800
MIN_DISK_MB=5120
MIN_INODES=50000
FOREIGN_WAIT_SEC=120
COOLDOWN_MAX_SEC=600
MONITOR_INTERVAL_SEC=5
TERM_GRACE_SEC=20
BUDGET_SCREEN_SEC=900
BUDGET_REPACK_SEC=600

# ---------------------------------------------------------------- state ----
CUR_NAME=""
CUR_PID=""
CUR_START=""
CUR_PGID=""
CUR_CMD=""
CUR_EMERGENCY=""
CUR_OOM=""
CUR_TEMP_MAX=0
RC=0
FATAL=""
STATUS=ok
REAL_RUN=0
FINALIZED=0
RUN_ID=""
RUN=""
LOG=""
STATE_RUN=""
RUN_LOG=""
RUN_T0=0
BUDGET_SEC=0
BLOCK=""
BLOCK_REQUIRED=""
P_BLOCK=""
P_ID=""
P_STARTED=""
P_OUT=""
P_ERR=""
PROVENANCE=unknown
RUN_STARTED=""
THERM_SEEN=no
FINAL_EXIT_CODE=0

CPUL_ZONE=""
CPUB_ZONE=""

# ---------------------------------------------------------------- basics ---
_ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }
_epoch() { date +%s; }

say() {
    local msg
    msg="$(_ts) $*"
    if [[ -n "${RUN_LOG:-}" ]]; then
        printf '%s\n' "$msg" >>"$RUN_LOG" 2>/dev/null || true
    fi
    printf '%s\n' "$msg" >&2
}

die_guard() {
    say "REFUSED: $*"
    mkdir -p "$LOGS_ROOT" 2>/dev/null || true
    printf '%s\tGUARD_REFUSED\t%s\n' "$(_ts)" "$*" >>"$LOGS_ROOT/refusals.log" 2>/dev/null || true
    exit 2
}

set_fatal() {
    # first fatal reason wins, so the root cause is preserved
    [[ -n "${FATAL:-}" ]] || FATAL=$1
}

# --------------------------------------------------------------- guards ----
guard_identity() {
    local cg env_val uid
    if [[ ${PASS1_CHECK_MODE:-0} == 1 ]]; then
        say "check mode: identity guard intentionally skipped (no workload will run)"
        return 0
    fi

    env_val=${LLAMA_OPT_CONTAINER:-}
    if [[ "$env_val" != "$SERVICE_NAME" ]]; then
        die_guard "$ENV_KEY='${env_val:-<unset>}' but '$SERVICE_NAME' is required"
    fi
    [[ -r /proc/self/cgroup ]] || die_guard "/proc/self/cgroup is not readable"
    cg=$(cat /proc/self/cgroup)
    if [[ ! "$cg" =~ ${SERVICE_NAME}\.service ]]; then
        die_guard "/proc/self/cgroup does not contain '${SERVICE_NAME}.service': $cg"
    fi
    [[ -d /run/systemd/system ]] || die_guard "not a systemd-managed system"
    uid=$(id -u)
    if [[ "$uid" == "0" ]]; then
        die_guard "running as root; expected User=david (uid 1001)"
    fi

    # Outer containment must actually be in force: a finite memory.max that is
    # no larger than the board's RAM. This is the second containment layer.
    local mx
    if ! mx=$(cg_mem_max_mb); then
        die_guard "cannot read cgroup memory.max; outer containment unverified"
    fi
    if (( mx > 3072 )); then
        die_guard "cgroup memory.max=${mx}M is above the expected 2600M cap"
    fi

    say "identity ok: user=$(id -un) uid=$uid cgroup=$cg memory.max=${mx}M"
}

acquire_lock() {
    mkdir -p "$STATE_MAIN"
    chmod 700 "$STATE_MAIN" 2>/dev/null || true
    exec 9>>"$LOCK_FILE"
    if ! flock -n 9; then
        local holder
        holder=$(cat "$LOCK_FILE.owner" 2>/dev/null || echo unknown)
        die_guard "another runner holds $LOCK_FILE (owner=$holder)"
    fi
    printf 'run_id=%s pid=%s started=%s\n' "$RUN_ID" "$$" "$(_ts)" >"$LOCK_FILE.owner"
    say "lock acquired: $LOCK_FILE"
}

release_lock() { rm -f "$LOCK_FILE.owner" 2>/dev/null || true; }

# -------------------------------------------------------------- thermal ----
find_zone() {
    local want=$1 z
    for z in /sys/class/thermal/thermal_zone*; do
        [[ -r "$z/type" && -r "$z/temp" ]] || continue
        if [[ "$(cat "$z/type" 2>/dev/null)" == "$want" ]]; then
            printf '%s' "$z"
            return 0
        fi
    done
    return 1
}

read_temp_mc() {
    local z=$1 v
    [[ -n "$z" && -r "$z/temp" ]] || return 1
    v=$(cat "$z/temp" 2>/dev/null) || return 1
    [[ "$v" =~ ^-?[0-9]+$ ]] || return 1
    (( v > 1000 && v < 200000 )) || return 1
    printf '%s' "$v"
}

temps_max_mc() {
    local a b m
    a=$(read_temp_mc "$CPUL_ZONE") || return 1
    b=$(read_temp_mc "$CPUB_ZONE") || return 1
    m=$a
    if (( b > m )); then
        m=$b
    fi
    printf '%s' "$m"
}

init_thermal() {
    CPUL_ZONE=$(find_zone cpul_thermal_zone) || return 1
    CPUB_ZONE=$(find_zone cpub_thermal_zone) || return 1
    [[ -n "$CPUL_ZONE" && -n "$CPUB_ZONE" ]] || return 1
    temps_max_mc >/dev/null || return 1
    say "thermal zones: cpu_l=$CPUL_ZONE cpu_b=$CPUB_ZONE"
    return 0
}

cooldown_wait() {
    local deadline t
    deadline=$(( $(_epoch) + COOLDOWN_MAX_SEC ))
    while (( $(_epoch) < deadline )); do
        if [[ -e "$STOP_FILE" ]]; then
            set_fatal stop_requested
            return 1
        fi
        if t=$(temps_max_mc); then
            if (( t < THERM_RESUME_MC )); then
                say "cooldown complete at ${t}mC"
                return 0
            fi
        fi
        sleep 15
    done
    say "cooldown timed out after ${COOLDOWN_MAX_SEC}s"
    return 1
}

# --------------------------------------------------------------- memory ----
mem_avail_mb() {
    local kb
    kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo) || return 1
    [[ "$kb" =~ ^[0-9]+$ ]] || return 1
    printf '%s' $(( kb / 1024 ))
}

cg_self_dir() {
    local p
    p=$(awk -F: '$1=="0"{print $3; exit}' /proc/self/cgroup 2>/dev/null) || return 1
    [[ -n "$p" ]] || return 1
    if [[ "$p" == "/" ]]; then
        printf '/sys/fs/cgroup'
    else
        printf '/sys/fs/cgroup%s' "$p"
    fi
}

cg_read() {
    local base f
    base=$(cg_self_dir) || return 1
    f=$base/$1
    [[ -r "$f" ]] || f=/sys/fs/cgroup/$1
    [[ -r "$f" ]] || return 1
    cat "$f" 2>/dev/null
}

cg_mem_max_mb() {
    local v
    v=$(cg_read memory.max) || return 1
    [[ "$v" =~ ^[0-9]+$ ]] || return 1
    printf '%s' $(( v / 1024 / 1024 ))
}

cg_mem_current_mb() {
    local v
    v=$(cg_read memory.current) || return 1
    [[ "$v" =~ ^[0-9]+$ ]] || return 1
    printf '%s' $(( v / 1024 / 1024 ))
}

# Non-reclaimable charge: memory.current minus inactive page cache. Cached model
# pages are reclaimable, so counting them would trip the headroom gate early.
cg_mem_unreclaimable_mb() {
    local cur stat inact
    cur=$(cg_read memory.current) || return 1
    [[ "$cur" =~ ^[0-9]+$ ]] || return 1
    stat=$(cg_read memory.stat) || return 1
    inact=$(awk '$1=="inactive_file"{print $2}' <<<"$stat")
    [[ "$inact" =~ ^[0-9]+$ ]] || inact=0
    (( cur > inact )) || { printf '0'; return 0; }
    printf '%s' $(( (cur - inact) / 1024 / 1024 ))
}

cg_oom_kills() {
    local v
    v=$(cg_read memory.events) || return 1
    awk '$1=="oom_kill"{print $2}' <<<"$v"
}

swap_used_kb() {
    awk 'NR>1{s+=$4} END{print s+0}' /proc/swaps 2>/dev/null || printf '0'
}

disk_ok() {
    local avail ifree
    avail=$(df -Pk "$WORK" 2>/dev/null | awk 'NR==2{print $4}')
    [[ "$avail" =~ ^[0-9]+$ ]] || return 1
    (( avail >= MIN_DISK_MB * 1024 )) || return 1
    ifree=$(df -Pi "$WORK" 2>/dev/null | awk 'NR==2{print $4}')
    [[ "$ifree" =~ ^[0-9]+$ ]] || return 1
    (( ifree >= MIN_INODES )) || return 1
    return 0
}

# ------------------------------------------------------------ proc utils ---
proc_fields() { # pid -> fields after comm (state ppid pgrp session ...)
    local pid=$1 s
    [[ -r "/proc/$pid/stat" ]] || return 1
    s=$(</proc/"$pid"/stat) || return 1
    s=${s##*\)}
    printf '%s' "$s"
}

proc_starttime() { proc_fields "$1" | awk '{print $20}'; }
proc_pgrp() { proc_fields "$1" | awk '{print $3}'; }
proc_sid() { proc_fields "$1" | awk '{print $4}'; }

verify_owned() {
    [[ -n "${CUR_PID:-}" && -n "${CUR_START:-}" && -n "${CUR_PGID:-}" ]] || return 1
    [[ "$CUR_PID" != "$$" && "$CUR_PID" != "$PPID" ]] || return 1
    [[ "$CUR_PGID" == "$CUR_PID" ]] || return 1
    local st pg
    st=$(proc_starttime "$CUR_PID" 2>/dev/null) || return 1
    [[ "$st" == "$CUR_START" ]] || return 1
    pg=$(proc_pgrp "$CUR_PID" 2>/dev/null) || return 1
    [[ "$pg" == "$CUR_PGID" ]] || return 1
    return 0
}

verify_owned_comm() { # expected command path
    local want have
    [[ -n "${CUR_PID:-}" && -r "/proc/$CUR_PID/comm" ]] || return 1
    want=$(basename "$1")
    have=$(<"/proc/$CUR_PID/comm") || return 1
    [[ "${have:0:15}" == "${want:0:15}" ]] || return 1
    return 0
}

signal_owned() { # signal
    local sig=$1
    [[ -n "${CUR_PID:-}" ]] || return 0
    if ! verify_owned; then
        say "refusing ${sig}: ownership mismatch for pid=${CUR_PID} start=${CUR_START} pgid=${CUR_PGID}"
        return 1
    fi
    # Negative PGID == the session this runner created. Nothing else can be
    # in it, and the outer systemd cgroup is the second containment layer.
    kill -s "$sig" -- "-$CUR_PGID" 2>/dev/null || true
    say "sent ${sig} to owned pgid -${CUR_PGID} (pid=${CUR_PID} start=${CUR_START})"
    return 0
}

wait_owned_exit() { # pid seconds
    local pid=$1 secs=$2 i
    for (( i = 0; i < secs * 10; i++ )); do
        kill -0 "$pid" 2>/dev/null || return 0
        sleep 0.1
    done
    return 1
}

reap_launcher_bounded() { # launcher seconds -> sets RC, 0 reaped / 1 still running
    local l=$1 secs=$2 i
    for (( i = 0; i < secs * 10; i++ )); do
        if ! kill -0 "$l" 2>/dev/null; then
            break
        fi
        sleep 0.1
    done
    if kill -0 "$l" 2>/dev/null; then
        RC=90
        return 1
    fi
    if wait "$l" 2>/dev/null; then
        RC=0
    else
        RC=$?
    fi
    return 0
}

terminate_owned() { # reason
    local reason=${1:-cleanup}
    [[ -n "${CUR_PID:-}" ]] || return 0
    say "terminating owned group (${reason})"
    signal_owned TERM || return 1
    if ! wait_owned_exit "$CUR_PID" "$TERM_GRACE_SEC"; then
        say "owned group did not exit after ${TERM_GRACE_SEC}s; KILL"
        signal_owned KILL || return 1
        wait_owned_exit "$CUR_PID" 5 || say "owned group still present after KILL"
    fi
    return 0
}

abort_owned_if_any() {
    if [[ -n "${CUR_PID:-}" ]]; then
        terminate_owned "exit path" || true
    fi
    CUR_PID=""
    CUR_START=""
    CUR_PGID=""
}

# ----------------------------------------------------- foreign workload ----
foreign_load_pids() {
    local my_sid p pid comm sid cl
    # comm is truncated to 15 characters: llama-perplexity -> llama-perplexit
    local heavy=" llama-bench llama-cli llama-server llama-quantize llama-perplexit llama-imatrix llm_bench llm_demo mnn MNN cmake ninja cc1 cc1plus gcc g++ clang clang++ ld ld.bfd ld.gold make "
    my_sid=$(proc_sid $$) || my_sid=""
    for p in /proc/[0-9]*; do
        pid=${p#/proc/}
        if [[ "$pid" == "$$" ]]; then
            continue
        fi
        [[ -r "$p/comm" ]] || continue
        comm=$(<"$p/comm" 2>/dev/null) || continue
        if [[ "$heavy" != *" $comm "* ]]; then
            [[ -r "$p/cmdline" ]] || continue
            cl=$(tr '\0' ' ' <"$p/cmdline" 2>/dev/null) || continue
            if [[ ! "$cl" =~ (llama-bench|llama-quantize|convert_hf_to_gguf|quantize)\.py ]]; then
                continue
            fi
        fi
        sid=$(proc_sid "$pid" 2>/dev/null) || continue
        if [[ -n "$my_sid" && "$sid" == "$my_sid" ]]; then
            continue
        fi
        printf '%s %s\n' "$pid" "$comm"
    done
}

ensure_no_foreign_load() {
    local label=$1 found deadline
    deadline=$(( $(_epoch) + FOREIGN_WAIT_SEC ))
    while :; do
        found=$(foreign_load_pids)
        if [[ -z "$found" ]]; then
            return 0
        fi
        if (( $(_epoch) >= deadline )); then
            say "gate[$label]: foreign heavy processes still running after ${FOREIGN_WAIT_SEC}s:"
            while read -r pid comm; do say "  pid=$pid comm=$comm"; done <<<"$found"
            return 1
        fi
        say "gate[$label]: waiting for foreign heavy processes ($(wc -l <<<"$found"))"
        sleep 5
    done
}

# ----------------------------------------------------------- health/state --
health_require_units() {
    local out unit rc=0
    [[ -x "$HEALTH_SH" ]] || { say "health: $HEALTH_SH missing or not executable"; return 1; }
    out=$(timeout 20 "$HEALTH_SH" 2>&1) || rc=$?
    mkdir -p "$STATE_RUN" 2>/dev/null || true
    printf '%s\n' "$out" >"$STATE_RUN/health.last" 2>/dev/null || true
    if (( rc != 0 )); then
        say "health: protected_health.sh exited $rc"
        return 1
    fi
    for unit in orangepi-status.service ssh.service tailscaled.service \
                NetworkManager.service caddy.service; do
        if ! grep -qx "service: ${unit}=active" <<<"$out"; then
            say "health: protected unit not active: $unit"
            return 1
        fi
    done
    return 0
}

health_snapshot() { # tag
    local tag=$1 out=$LOG/health.log
    {
        printf '### health[%s] %s\n' "$tag" "$(_ts)"
        if [[ -x "$HEALTH_SH" ]]; then
            timeout 20 "$HEALTH_SH" 2>&1 || printf 'health script exit=%s\n' "$?"
        else
            printf 'health script missing\n'
        fi
    } >>"$out" 2>/dev/null || true
}

log_resources() { # tag
    local tag=$1 out=$LOG/resources.tsv
    local cpul cpub mx mem swap cur max gov0 gov4 f0 f4
    cpul=$(read_temp_mc "$CPUL_ZONE" 2>/dev/null || printf -- '-1')
    cpub=$(read_temp_mc "$CPUB_ZONE" 2>/dev/null || printf -- '-1')
    mx=$(temps_max_mc 2>/dev/null || printf -- '-1')
    mem=$(mem_avail_mb 2>/dev/null || printf -- '-1')
    swap=$(swap_used_kb 2>/dev/null || printf -- '-1')
    cur=$(cg_mem_current_mb 2>/dev/null || printf -- '-1')
    max=$(cg_mem_max_mb 2>/dev/null || printf -- '-1')
    gov0=$([[ -r /sys/devices/system/cpu/cpufreq/policy0/scaling_governor ]] && cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor || printf 'na')
    f0=$([[ -r /sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq ]] && cat /sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq || printf -- '-1')
    gov4=$([[ -r /sys/devices/system/cpu/cpufreq/policy4/scaling_governor ]] && cat /sys/devices/system/cpu/cpufreq/policy4/scaling_governor || printf 'na')
    f4=$([[ -r /sys/devices/system/cpu/cpufreq/policy4/scaling_cur_freq ]] && cat /sys/devices/system/cpu/cpufreq/policy4/scaling_cur_freq || printf -- '-1')
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$(_ts)" "$tag" "$cpul" "$cpub" "$mx" "$mem" "$swap" "$cur" "$max" \
        "$gov0" "$f0" "$gov4:$f4" >>"$out" 2>/dev/null || true
}

heartbeat() { # phase point
    local phase=$1 point=$2 tmp=$RESULTS_ROOT/heartbeat.json.tmp
    {
        printf '{"run_id":"%s","phase":"%s","point":"%s","updated_epoch":%s,' \
            "$RUN_ID" "$phase" "$point" "$(_epoch)"
        printf '"updated_iso":"%s","fatal":"%s"}\n' "$(_ts)" "${FATAL:-}"
    } >"$tmp" 2>/dev/null || return 0
    mv -f "$tmp" "$RESULTS_ROOT/heartbeat.json" 2>/dev/null || true
}

record_point() { # block point status rc started ended artifact reason
    local block=$1 point=$2 status=$3 rc=$4 started=$5 ended=$6 artifact=$7 reason=${8:-}
    reason=${reason//$'\t'/ }
    reason=${reason//$'\n'/ }
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$block" "$point" "$status" "$rc" "$started" "$ended" "$artifact" "$reason" \
        >>"$RUN/manifest.tsv"
}

# ------------------------------------------------------------------ gate ---
resource_gate() { # label
    local label=$1 t mem mx cur
    if ! t=$(temps_max_mc); then
        set_fatal thermal_unreadable
        say "gate[$label]: cpu temperature unreadable; refusing to continue"
        return 1
    fi
    if (( t >= THERM_ABORT_MC )); then
        set_fatal thermal_abort
        THERM_SEEN=yes
        say "gate[$label]: ${t}mC >= ${THERM_ABORT_MC}mC; aborting new work"
        return 1
    fi
    if (( t >= THERM_RESUME_MC )); then
        say "gate[$label]: ${t}mC >= ${THERM_RESUME_MC}mC; cooling before continuing"
        if ! cooldown_wait; then
            set_fatal thermal_cooldown_timeout
            return 1
        fi
    fi
    if ! mem=$(mem_avail_mb); then
        set_fatal mem_unreadable
        say "gate[$label]: MemAvailable unreadable"
        return 1
    fi
    if (( mem < MIN_MEM_AVAIL_MB )); then
        set_fatal mem_low
        say "gate[$label]: MemAvailable ${mem}M < ${MIN_MEM_AVAIL_MB}M"
        return 1
    fi
    if mx=$(cg_mem_max_mb) && cur=$(cg_mem_unreclaimable_mb); then
        if (( mx - cur < MIN_CG_HEADROOM_MB )); then
            set_fatal cgroup_headroom
            say "gate[$label]: cgroup headroom $(( mx - cur ))M < ${MIN_CG_HEADROOM_MB}M (max=${mx}M unreclaimable=${cur}M)"
            return 1
        fi
    fi
    if ! disk_ok; then
        set_fatal disk_low
        say "gate[$label]: disk/inode headroom below floor"
        return 1
    fi
    if [[ -e "$STOP_FILE" ]]; then
        set_fatal stop_requested
        say "gate[$label]: stop file present: $STOP_FILE"
        return 1
    fi
    if ! ensure_no_foreign_load "$label"; then
        set_fatal foreign_load
        return 1
    fi
    return 0
}

# ------------------------------------------------------------ containment --
run_contained() { # point out err cmd...
    local point=$1 out=$2 err=$3
    shift 3
    local -a cmd=("$@")
    local launcher pidfile=$STATE_RUN/current.pid i oom_before oom_after
    local emergency="" rc=0

    CUR_NAME=$point
    CUR_CMD=$(printf '%q ' "${cmd[@]}")
    CUR_PID=""
    CUR_START=""
    CUR_PGID=""
    CUR_EMERGENCY=""
    CUR_OOM=""
    CUR_TEMP_MAX=0
    RC=0

    mkdir -p "$(dirname "$out")" "$(dirname "$err")"
    : >"$out"
    : >"$err"
    rm -f "$pidfile"
    oom_before=$(cg_oom_kills 2>/dev/null || printf 'unknown')

    say "exec[$point]: $CUR_CMD"

    setsid --wait --fork bash -c '
        f=$1
        shift
        cmd=("$@")
        s=$(cat /proc/$$/stat) || exit 90
        s=${s#*\)}
        set -- $s
        printf "%d %s\n" "$$" "${20}" > "$f" || exit 90
        exec "${cmd[@]}"
    ' _ "$pidfile" "${cmd[@]}" >"$out" 2>"$err" &
    launcher=$!

    for (( i = 0; i < 200; i++ )); do
        if [[ -s "$pidfile" ]]; then
            break
        fi
        if ! kill -0 "$launcher" 2>/dev/null; then
            break
        fi
        sleep 0.05
    done

    if [[ ! -s "$pidfile" ]]; then
        say "exec[$point]: child never recorded its identity"
        if ! reap_launcher_bounded "$launcher" 60; then
            say "exec[$point]: no identity recorded and child still running; no signal sent"
            say "exec[$point]: outer systemd cgroup (KillMode=control-group) is the only cleanup"
            set_fatal harness_error
            RC=90
            return 0
        fi
        rc=$RC
        if (( rc == 0 )); then rc=90; fi
        RC=$rc
        set_fatal harness_error
        return 0
    fi

    { read -r CUR_PID CUR_START <"$pidfile"; } || true
    CUR_PGID=$CUR_PID
    local rec_pid=$CUR_PID rec_start=$CUR_START
    # The pidfile is written by the wrapper bash just before `exec`, so comm can
    # still read "bash" for a moment. PID/PGID/starttime survive exec unchanged;
    # only comm needs a short bounded re-check.
    local ident_ok=0
    for (( i = 0; i < 40; i++ )); do
        if verify_owned && verify_owned_comm "${cmd[0]}"; then
            ident_ok=1
            break
        fi
        [[ -e "/proc/$CUR_PID" ]] || break
        sleep 0.05
    done
    if (( ident_ok == 0 )); then
        if [[ ! -e "/proc/$CUR_PID" ]]; then
            # Short command finished before it could be verified. Nothing is
            # signalled and nothing is assumed: the exit status is still read
            # from the reaping launcher below.
            say "exec[$point]: pid=$CUR_PID already exited before verification"
            CUR_PID=""
            CUR_START=""
            CUR_PGID=""
        else
            say "exec[$point]: identity verification failed (pid=${CUR_PID} start=${CUR_START}); not signalling"
            set_fatal harness_error
            if ! reap_launcher_bounded "$launcher" 30; then
                say "exec[$point]: child still running with unverified identity; no signal sent"
                say "exec[$point]: outer systemd cgroup (KillMode=control-group, RuntimeMaxSec) must reap it"
            fi
            CUR_PID=""
            CUR_START=""
            CUR_PGID=""
            RC=90
            return 0
        fi
    fi
    if [[ -n "$CUR_PID" ]]; then
        say "owns pid=$CUR_PID pgid=$CUR_PGID starttime=$CUR_START"
    fi

    while [[ -n "$CUR_PID" ]] && kill -0 "$CUR_PID" 2>/dev/null; do
        if [[ -e "$STOP_FILE" ]]; then
            emergency=stop_requested
            break
        fi
        local t
        if ! t=$(temps_max_mc); then
            emergency=thermal_unreadable
            break
        fi
        if (( t > CUR_TEMP_MAX )); then
            CUR_TEMP_MAX=$t
        fi
        if (( t >= THERM_ABORT_MC )); then
            THERM_SEEN=yes
        fi
        if (( t >= THERM_EMERG_MC )); then
            emergency=thermal_emergency
            break
        fi
        sleep "$MONITOR_INTERVAL_SEC"
    done

    if [[ -n "$emergency" ]]; then
        say "exec[$point]: emergency=$emergency; terminating owned group only"
        terminate_owned "$emergency" || true
        set_fatal "$emergency"
    fi

    if ! reap_launcher_bounded "$launcher" 60; then
        say "exec[$point]: child not reaped within 60s after containment; not waiting forever"
        say "exec[$point]: outer systemd cgroup (KillMode=control-group) is the fallback"
        set_fatal harness_error
        RC=90
        CUR_PID=""
        CUR_START=""
        CUR_PGID=""
        return 0
    fi
    rc=$RC

    oom_after=$(cg_oom_kills 2>/dev/null || printf 'unknown')
    if [[ "$oom_before" =~ ^[0-9]+$ && "$oom_after" =~ ^[0-9]+$ ]]; then
        if (( oom_after > oom_before )); then CUR_OOM=yes; else CUR_OOM=no; fi
    else
        CUR_OOM=unknown
    fi
    if [[ -z "$emergency" ]]; then
        if (( rc == 9 || rc == 137 )); then
            CUR_OOM=yes
        fi
    fi

    RC=$rc
    CUR_EMERGENCY=$emergency
    local cmd_field=$CUR_CMD
    cmd_field=${cmd_field//$'\t'/ }
    cmd_field=${cmd_field//$'\n'/ }
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$(_ts)" "$point" "$rc" "$rec_pid" "$rec_pid" "$rec_start" \
        "${emergency:-none}" "${CUR_OOM}" "$CUR_TEMP_MAX" "$cmd_field" \
        >>"$RUN/commands.tsv"

    say "exit[$point]: rc=$rc oom=${CUR_OOM} emergency=${emergency:-none} temp_max=${CUR_TEMP_MAX}mC"

    # Process is reaped here (setsid --wait); clear the ownership record so a
    # later EXIT cannot signal a recycled PID.
    CUR_PID=""
    CUR_START=""
    CUR_PGID=""
    return 0
}

# ------------------------------------------------------- point lifecycle ---
point_begin() { # block point
    P_BLOCK=$1
    P_ID=$2
    P_STARTED=$(_ts)
    P_OUT=""
    P_ERR=""
    if [[ -n "${FATAL:-}" ]]; then
        record_point "$P_BLOCK" "$P_ID" skipped "" "$P_STARTED" "$P_STARTED" "" "fatal=${FATAL}"
        return 1
    fi
    if ! resource_gate "$P_ID"; then
        record_point "$P_BLOCK" "$P_ID" skipped "" "$P_STARTED" "$(_ts)" "" "gate:${FATAL}"
        return 1
    fi
    heartbeat "$P_BLOCK" "$P_ID"
    return 0
}

# Any point that is not "ok" - mandatory or optional - stops all subsequent
# work. There is no retry and no best-effort continuation.
point_finish_llama() { # shapes required
    local shapes=$1 required=$2 n status reason artifact
    artifact=${P_OUT#"$RUN"/}
    n=0
    if [[ -s "$P_OUT" ]]; then
        if n=$(python3 "$SCRIPTS_DIR/pass1-validate.py" llamabench "$P_OUT" "$shapes" 2>>"$RUN_LOG"); then
            status=ok
            reason="validated:$n"
        else
            status=ambiguous
            reason="jsonl validation failed (expected shapes=$shapes)"
        fi
    else
        status=ambiguous
        reason="empty output (expected shapes=$shapes)"
    fi

    if [[ -n "${CUR_EMERGENCY:-}" ]]; then
        status=aborted
        reason="emergency=${CUR_EMERGENCY}"
    elif [[ "${CUR_OOM:-}" == "yes" ]]; then
        set_fatal oom
        status=failed
        reason="oom_killed rc=$RC"
    elif (( RC != 0 )); then
        status=failed
        reason="rc=$RC"
    fi

    record_point "$P_BLOCK" "$P_ID" "$status" "$RC" "$P_STARTED" "$(_ts)" "$artifact" "$reason"
    if [[ "$status" != ok ]]; then
        say "point[$P_ID]: status=$status reason=$reason (required=$required)"
        set_fatal ambiguous_result
    fi
}

point_finish_membench() { # reps required
    local reps=$1 required=$2 status reason artifact
    artifact=${P_OUT#"$RUN"/}
    if [[ -n "${CUR_EMERGENCY:-}" ]]; then
        status=aborted
        reason="emergency=${CUR_EMERGENCY}"
    elif [[ "${CUR_OOM:-}" == "yes" ]]; then
        set_fatal oom
        status=failed
        reason="oom_killed rc=$RC"
    elif (( RC != 0 )); then
        status=failed
        reason="rc=$RC"
    elif python3 "$SCRIPTS_DIR/pass1-validate.py" membench "$P_OUT" "$reps" 2>>"$RUN_LOG"; then
        status=ok
        reason="reps=$reps"
    else
        status=ambiguous
        reason="jsonl validation failed (expected reps=$reps)"
    fi

    record_point "$P_BLOCK" "$P_ID" "$status" "$RC" "$P_STARTED" "$(_ts)" "$artifact" "$reason"
    if [[ "$status" != ok ]]; then
        say "point[$P_ID]: status=$status reason=$reason (required=$required)"
        set_fatal ambiguous_result
    fi
}

# ------------------------------------------------------------- inventory ---
_sha() {
    local f=$1
    [[ -r "$f" ]] || { printf 'missing'; return 0; }
    sha256sum "$f" 2>/dev/null | awk '{print $1}'
}

capture_inventory() { # before|after
    local tag=$1
    local out=$RUN/inventory.$tag.tsv dirty status_sha
    dirty=$(git -C "$LLAMA_DIR" status --porcelain=v1 2>/dev/null | wc -l || printf 'ERR')
    status_sha=$(git -C "$LLAMA_DIR" status --porcelain=v1 2>/dev/null | sha256sum | awk '{print $1}')
    {
        printf 'captured\t%s\n' "$(_ts)"
        printf 'git_head\t%s\n' "$(git -C "$LLAMA_DIR" rev-parse HEAD 2>/dev/null || printf 'ERR')"
        printf 'git_describe\t%s\n' "$(git -C "$LLAMA_DIR" describe --tags --always --dirty 2>/dev/null || printf 'ERR')"
        printf 'git_dirty_entries\t%s\n' "$dirty"
        printf 'git_status_sha256\t%s\n' "$status_sha"
        printf 'bin_llama_bench\t%s\n' "$(_sha "$LLAMA_BIN/llama-bench")"
        printf 'bin_libllama\t%s\n' "$(_sha "$LLAMA_BIN/libllama.so")"
        printf 'bin_libggml_cpu\t%s\n' "$(_sha "$LLAMA_BIN/libggml-cpu.so")"
        printf 'model_big\t%s\n' "$(_sha "$MODEL_BIG")"
        printf 'model_small\t%s\n' "$(_sha "$MODEL_SMALL")"
        printf 'model_big_path\t%s\n' "$MODEL_BIG"
        printf 'model_small_path\t%s\n' "$MODEL_SMALL"
        printf 'nproc\t%s\n' "$(nproc)"
        printf 'llama_bench_version\t%s\n' "$("$LLAMA_BIN/llama-bench" --version 2>&1 | tr '\n' ' ' | head -c 300)"
    } >"$out"
    say "inventory captured: $out"
}

compare_inventory() {
    local key a b
    PROVENANCE=ok
    for key in git_head git_dirty_entries git_status_sha256 bin_llama_bench \
               bin_libllama bin_libggml_cpu model_big model_small; do
        a=$(awk -F'\t' -v k="$key" '$1==k{print $2}' "$RUN/inventory.before.tsv" 2>/dev/null || true)
        b=$(awk -F'\t' -v k="$key" '$1==k{print $2}' "$RUN/inventory.after.tsv" 2>/dev/null || true)
        if [[ -z "$a" || "$a" != "$b" ]]; then
            PROVENANCE=mismatch
            say "inventory: $key changed or unreadable (before='$a' after='$b')"
        fi
    done
    printf 'provenance\t%s\n' "$PROVENANCE" >>"$RUN/inventory.after.tsv"
    if [[ "$PROVENANCE" != ok ]]; then
        set_fatal provenance_mismatch
    fi
}

# ------------------------------------------------------------- finalize ----
missing_mandatory_count() {
    [[ -s "$RUN/plan.tsv" && -s "$RUN/manifest.tsv" ]] || { printf '999'; return 0; }
    awk -F'\t' '
        NR==FNR { if ($3=="ok") ok[$2]=1; next }
        $3=="1" && !($2 in ok) { n++ }
        END { print n+0 }
    ' "$RUN/manifest.tsv" "$RUN/plan.tsv"
}

derive_status() {
    case "${FATAL:-}" in
        "")
            STATUS=ok
            ;;
        oom)
            STATUS=oom
            ;;
        thermal_*|stop_requested|signal_*|mem_low|mem_unreadable|cgroup_headroom|disk_low|foreign_load|topology)
            STATUS=aborted
            ;;
        time_budget)
            STATUS=partial
            ;;
        *)
            STATUS=failed
            ;;
    esac
    if [[ "$STATUS" == ok ]]; then
        if (( $(missing_mandatory_count) > 0 )); then
            STATUS=partial
        fi
    fi
    if [[ "$STATUS" == ok ]]; then
        STATUS=complete
    fi
}

status_exit_code() {
    case "$STATUS" in
        complete) printf '0' ;;
        partial) printf '3' ;;
        aborted) printf '4' ;;
        oom) printf '6' ;;
        failed) printf '5' ;;
        *) printf '5' ;;
    esac
}

write_complete() { # exit_code
    local code=$1 tmp=$RESULTS_ROOT/COMPLETE.json.tmp
    local mandatory_total mandatory_ok optional_skipped
    mandatory_total=$(awk -F'\t' '$3=="1"' "$RUN/plan.tsv" 2>/dev/null | wc -l || printf '0')
    mandatory_ok=$(awk -F'\t' '
        NR==FNR { if ($3=="ok") ok[$2]=1; next }
        $3=="1" && ($2 in ok) { n++ }
        END { print n+0 }
    ' "$RUN/manifest.tsv" "$RUN/plan.tsv" 2>/dev/null || printf '0')
    optional_skipped=$(awk -F'\t' '
        NR==FNR { if ($3=="ok") ok[$2]=1; next }
        $3=="0" && !($2 in ok) { n++ }
        END { print n+0 }
    ' "$RUN/manifest.tsv" "$RUN/plan.tsv" 2>/dev/null || printf '0')

    {
        printf '{"run_id":"%s","status":"%s","exit_code":%s,"reason":"%s",' \
            "$RUN_ID" "$STATUS" "$code" "${FATAL:-none}"
        printf '"started":"%s","ended":"%s",' "$RUN_STARTED" "$(_ts)"
        printf '"mandatory_total":%s,"mandatory_ok":%s,"optional_skipped":%s,' \
            "$mandatory_total" "$mandatory_ok" "$optional_skipped"
        printf '"provenance":"%s","summary":"%s","manifest":"%s","raw_dir":"%s",' \
            "$PROVENANCE" "$SUMMARY_MD" "$RUN/manifest.tsv" "$RUN/raw"
        printf '"exit_conditions":{"oom":"%s","thermal":"%s","stop_file":"%s"}}\n' \
            "${CUR_OOM:-no}" "${THERM_SEEN:-no}" "$([[ -e "$STOP_FILE" ]] && echo yes || echo no)"
    } >"$tmp"
    mv -f "$tmp" "$RESULTS_ROOT/COMPLETE.json"
    say "completion marker written: $RESULTS_ROOT/COMPLETE.json status=$STATUS code=$code"
}

generate_summary() { # status exit_code
    local status=$1 code=$2
    local man="${RUN}/manifest.tsv"
    # never let an unset RUN turn this into /manifest.tsv
    if [[ -z "$RUN" || ! -s "$man" ]]; then
        say "summary: no manifest at '${man}', skipping"
        return 0
    fi
    if python3 "$SCRIPTS_DIR/pass1-report.py" \
            --run "$RUN" --work "$WORK" --out "$SUMMARY_MD.tmp" \
            --status "$status" --exit-code "$code" --reason "${FATAL:-none}" \
            2>>"$RUN_LOG"; then
        mv -f "$SUMMARY_MD.tmp" "$SUMMARY_MD"
        say "summary written: $SUMMARY_MD"
    else
        say "summary generation failed; raw data preserved at $RUN"
        rm -f "$SUMMARY_MD.tmp" 2>/dev/null || true
    fi
}

finalize() {
    if [[ "$FINALIZED" == 1 ]]; then
        return 0
    fi
    FINALIZED=1
    set +e
    if [[ "$REAL_RUN" == 1 ]]; then
        capture_inventory after
        compare_inventory
    fi
    derive_status
    FINAL_EXIT_CODE=$(status_exit_code)
    if [[ "$REAL_RUN" == 1 ]]; then
        generate_summary "$STATUS" "$FINAL_EXIT_CODE"
        write_complete "$FINAL_EXIT_CODE"
    fi
    set -e
}

on_exit() {
    local rc=$?
    trap - EXIT INT TERM ERR
    set +e
    abort_owned_if_any
    if [[ "$REAL_RUN" == 1 ]]; then
        finalize
        rc=$FINAL_EXIT_CODE
    fi
    release_lock
    set -e
    exit "$rc"
}

on_signal() { # name
    set_fatal "signal_$1"
    say "received SIG$1; cleanup will terminate only the owned process group"
    exit 143
}

on_error() { # rc line
    local rc=$1 line=$2
    say "harness error: rc=$rc at line $line"
    set_fatal harness_error
    exit 5
}
