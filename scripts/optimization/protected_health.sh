#!/usr/bin/env bash
# Read-only health and resource snapshot. Never sends signals or changes state.
set -u
export LC_ALL=C

printf 'timestamp: '
date -Is

for unit in orangepi-status.service ssh.service tailscaled.service NetworkManager.service caddy.service; do
    state=$(systemctl is-active "$unit" 2>/dev/null || true)
    printf 'service: %s=%s\n' "$unit" "${state:-unknown}"
done

systemctl show orangepi-status.service \
    -p MainPID -p MemoryCurrent -p ActiveState -p SubState --no-pager 2>/dev/null || true

free -b
swapon --show --bytes 2>/dev/null || cat /proc/swaps

for policy in /sys/devices/system/cpu/cpufreq/policy*; do
    [[ -r "$policy/scaling_cur_freq" ]] || continue
    printf 'cpufreq: %s governor=%s current=%s max=%s\n' \
        "$policy" \
        "$(cat "$policy/scaling_governor")" \
        "$(cat "$policy/scaling_cur_freq")" \
        "$(cat "$policy/scaling_max_freq")"
done

for zone in /sys/class/thermal/thermal_zone*; do
    [[ -r "$zone/temp" ]] || continue
    printf 'thermal: %s=%s\n' "$(cat "$zone/type")" "$(cat "$zone/temp")"
done

ps -eo pid,ppid,comm,rss,etimes,args --sort=-rss | head -15
