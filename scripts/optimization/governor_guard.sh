#!/usr/bin/env bash
# Run as root only for the duration of the benchmark session.
set -euo pipefail

WORK="${1:-/home/david/llama-opt}"
STATE_DIR="$WORK/state"
ORIGINAL="$STATE_DIR/governors.orig"
ACTIVE="$STATE_DIR/governor.active"
DONE="$STATE_DIR/done"

if [[ "$(id -u)" -ne 0 ]]; then
    echo "governor_guard must run as root" >&2
    exit 1
fi

mkdir -p "$STATE_DIR"
if [[ -e "$ORIGINAL" ]]; then
    echo "refusing to overwrite $ORIGINAL" >&2
    exit 1
fi

restore_governors() {
    if [[ -f "$ORIGINAL" ]]; then
        while read -r policy governor; do
            if [[ -n "${policy:-}" && -n "${governor:-}" && -w "$policy/scaling_governor" ]]; then
                printf '%s\n' "$governor" > "$policy/scaling_governor"
            fi
        done < "$ORIGINAL"
    fi
    rm -f "$ACTIVE"
}
trap restore_governors EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

: > "$ORIGINAL"
for policy in /sys/devices/system/cpu/cpufreq/policy*; do
    [[ -r "$policy/scaling_governor" && -w "$policy/scaling_governor" ]] || continue
    read -r governor < "$policy/scaling_governor"
    printf '%s %s\n' "$policy" "$governor" >> "$ORIGINAL"
    printf '%s\n' performance > "$policy/scaling_governor"
done

if [[ ! -s "$ORIGINAL" ]]; then
    echo "no writable cpufreq policies found" >&2
    exit 1
fi

date -Is > "$ACTIVE"

# The board runner creates DONE in its own EXIT trap. The timeout is a
# fallback only: it always restores the original governors before exiting.
for ((minute = 0; minute < 720; minute++)); do
    [[ -e "$DONE" ]] && exit 0
    sleep 60
done

echo "benchmark guard timeout reached; restoring governors" >&2
