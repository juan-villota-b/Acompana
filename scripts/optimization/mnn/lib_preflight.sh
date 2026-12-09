#!/usr/bin/env bash
# Shared fail-closed preflight for the LFM2.5 A/B runners.
#
# Source this file; do not execute it. Every check either passes or exits with a
# distinct code. There are no retries, no waits and no process kills.
#
# Exit codes owned by this library:
#   20  LLAMA_OPT_CONTAINER missing or not present in /proc/self/cgroup
#   21  external inference/build activity detected
#   22  thermal zone missing, unreadable, or >= 80 C
#   23  disk space or inode check failed
#   24  a known protected service is not active
#   25  required selection file missing or invalid

PF_CONTAINER=20
PF_ACTIVITY=21
PF_THERMAL=22
PF_DISK=23
PF_SERVICE=24
PF_SELECTION=25

pf_log() { printf '[preflight] %s\n' "$*" >&2; }
pf_fail() {
    local code="$1"
    shift
    printf 'preflight: %s\n' "$*" >&2
    exit "$code"
}

# The runners must only start inside the orchestrator's MemoryMax-contained
# transient service. The tag is injected by that service and must appear in the
# process cgroup, which is how we prove containment instead of trusting an env
# var alone.
require_container() {
    local tag="${LLAMA_OPT_CONTAINER:-}"
    if [[ -z "$tag" ]]; then
        pf_fail "$PF_CONTAINER" \
            "LLAMA_OPT_CONTAINER is empty. This runner must be started by the orchestrator inside a MemoryMax-contained transient service, not directly over SSH."
    fi
    if [[ "$tag" == *[[:space:]]* ]]; then
        pf_fail "$PF_CONTAINER" "LLAMA_OPT_CONTAINER must not contain whitespace (got: $tag)"
    fi
    if ! grep -Fq -- "$tag" /proc/self/cgroup; then
        printf 'preflight: LLAMA_OPT_CONTAINER=%s not found in /proc/self/cgroup:\n' "$tag" >&2
        sed 's/^/  /' /proc/self/cgroup >&2
        pf_fail "$PF_CONTAINER" "process is not inside the declared container/service cgroup"
    fi
    pf_log "container tag verified: $tag"
}

# External inference or build activity makes the measurement meaningless. We
# report the offending processes and abort; we never signal them.
check_no_external_activity() {
    local pattern='llama-server|llama-cli|llama-bench|llm_bench|llm_demo|cmake --build|cc1plus|ninja'
    local found
    found="$(pgrep -af "$pattern" 2>/dev/null | awk -v me="$$" -v parent="$PPID" '$1 != me && $1 != parent' || true)"
    if [[ -n "$found" ]]; then
        printf 'preflight: external inference or build activity detected:\n%s\n' "$found" >&2
        pf_fail "$PF_ACTIVITY" "reschedule; do not kill these processes"
    fi
    pf_log "no external inference/build activity"
}

max_thermal_mc() {
    local max=0 value zone
    for zone in /sys/class/thermal/thermal_zone*/temp; do
        [[ -r "$zone" ]] || continue
        value="$(cat "$zone" 2>/dev/null || echo 0)"
        [[ "$value" =~ ^[0-9]+$ ]] || continue
        if (( value > max )); then
            max="$value"
        fi
    done
    printf '%s\n' "$max"
}

require_thermal_headroom() {
    local max
    max="$(max_thermal_mc)"
    if (( max <= 0 )); then
        pf_fail "$PF_THERMAL" "no readable thermal zone; refusing to run blind"
    fi
    pf_log "max thermal zone: ${max} mC"
    if (( max >= 80000 )); then
        pf_fail "$PF_THERMAL" "temperature ${max} mC >= 80000 mC; cool down and reschedule (no hot restart)"
    fi
}

require_disk() {
    local path="$1" min_mb="$2" min_inodes="$3" avail_kb avail_inodes
    avail_kb="$(df -Pk "$path" | awk 'NR==2 { print $4 }')"
    avail_inodes="$(df -Pi "$path" | awk 'NR==2 { print $4 }')"
    pf_log "disk free: $((avail_kb / 1024)) MiB, inodes: ${avail_inodes} (${path})"
    (( avail_kb >= min_mb * 1024 )) || pf_fail "$PF_DISK" "need >= ${min_mb} MiB free on ${path}"
    (( avail_inodes >= min_inodes )) || pf_fail "$PF_DISK" "need >= ${min_inodes} free inodes on ${path}"
}

# Known protected units must be active when they exist. Units that are not
# installed on this board are recorded and skipped, never assumed healthy.
check_protected_services() {
    local unit
    for unit in ssh.service sshd.service tailscaled.service NetworkManager.service caddy.service orangepi-status.service; do
        if systemctl list-unit-files --no-legend "$unit" 2>/dev/null | grep -q .; then
            if ! systemctl is-active --quiet "$unit" 2>/dev/null; then
                pf_fail "$PF_SERVICE" "protected unit is not active: $unit"
            fi
            pf_log "protected unit active: $unit"
        else
            pf_log "protected unit not installed (skipped): $unit"
        fi
    done
}

governor_snapshot() {
    local value
    value="$(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor 2>/dev/null | sort -u | tr '\n' ' ')"
    printf '%s\n' "${value:-unknown}"
}

require_selection() {
    local path="$1"
    [[ -s "$path" ]] || pf_fail "$PF_SELECTION" "missing selection file: $path (run select_threads.py after screening)"
    python3 - "$path" <<'PY' || pf_fail "$PF_SELECTION" "selection file is not valid JSON with the expected keys: $path"
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
assert isinstance(data.get("mnn"), dict) or isinstance(data.get("llamacpp"), dict)
PY
}
