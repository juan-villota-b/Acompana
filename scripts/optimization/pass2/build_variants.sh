#!/usr/bin/env bash
# build_variants.sh - out-of-tree llama.cpp builds for Pass 2.
#
# Runs ONLY inside the transient service llama-opt-pass2-build (as david):
#   LLAMA_OPT_CONTAINER=llama-opt-pass2-build and that service in /proc/self/cgroup.
#
# Reads ~/llama.cpp sources (never writes them, never touches ~/llama.cpp/build).
# Writes only under ~/llama-opt/builds/<variant> and ~/llama-opt/logs/pass2-build.
#
# Variants (sequential, -j2, fail-stop, no retry):
#   tools   same flags as the production build + llama-quantize, llama-perplexity
#   noomp   identical except GGML_OPENMP=OFF (decode A/B; enables --poll)
#   lto     identical except GGML_LTO=ON (optional, only if PASS2_WITH_LTO=1)
#
# Exit: 0 ok, 2 guard, 3 preflight, 4 configure, 5 build, 6 verify.
set -Eeuo pipefail
export LC_ALL=C TZ=UTC CCACHE_DISABLE=1 PATH=/usr/local/bin:/usr/bin:/bin

SERVICE=llama-opt-pass2-build
WORK=/home/david/llama-opt
SRC=/home/david/llama.cpp
OUT_ROOT=$WORK/builds
LOG_ROOT=$WORK/logs/pass2-build
HEALTH=$WORK/bin/protected_health.sh
JOBS=${PASS2_JOBS:-2}
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
LOG_DIR=$LOG_ROOT/$STAMP

say() { printf '%s %s\n' "$(date -u +%H:%M:%SZ)" "$*" | tee -a "$LOG_DIR/run.log" >&2; }
die() { local c=$1; shift; say "FAIL($c): $*"; write_status "$c" "$*"; exit "$c"; }

write_status() {
    printf '{"stamp":"%s","exit_code":%s,"reason":"%s","finished":"%s"}\n' \
        "$STAMP" "$1" "$2" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$LOG_ROOT/STATUS.json.tmp"
    mv -f "$LOG_ROOT/STATUS.json.tmp" "$LOG_ROOT/STATUS.json"
}

# ---- guards (before any write) ---------------------------------------------
[[ "${LLAMA_OPT_CONTAINER:-}" == "$SERVICE" ]] || { echo "REFUSED: not in $SERVICE" >&2; exit 2; }
grep -q "${SERVICE}\.service" /proc/self/cgroup || { echo "REFUSED: cgroup mismatch" >&2; exit 2; }
[[ "$(id -u)" != 0 ]] || { echo "REFUSED: running as root" >&2; exit 2; }

mkdir -p "$LOG_DIR"
[[ "$JOBS" =~ ^[12]$ ]] || die 3 "PASS2_JOBS must be 1 or 2"

exec 9>>"$WORK/state/runner.lock"
flock -n 9 || die 2 "another runner holds $WORK/state/runner.lock"

preflight() {
    local t z mem avail out
    for z in cpul_thermal_zone cpub_thermal_zone; do
        t=""
        for p in /sys/class/thermal/thermal_zone*; do
            [[ "$(cat "$p/type" 2>/dev/null)" == "$z" ]] && t=$(cat "$p/temp" 2>/dev/null)
        done
        [[ "$t" =~ ^[0-9]+$ ]] || die 3 "thermal zone $z unreadable"
        (( t < 80000 )) || die 3 "$z at ${t}mC >= 80000"
    done
    mem=$(awk '/^MemAvailable:/{print int($2/1024)}' /proc/meminfo)
    (( mem >= 1200 )) || die 3 "MemAvailable ${mem}M < 1200M"
    avail=$(df -Pk "$WORK" | awk 'NR==2{print int($4/1024)}')
    (( avail >= 4096 )) || die 3 "disk ${avail}M < 4096M"
    out=$("$HEALTH" 2>&1) || die 3 "protected_health.sh failed"
    for u in orangepi-status ssh tailscaled NetworkManager caddy; do
        grep -qx "service: ${u}.service=active" <<<"$out" || die 3 "protected unit not active: $u"
    done
    if pgrep -x 'llama-bench|llama-server|llama-cli|llama-quantize|llama-perplexity|llm_bench|llm_demo' >/dev/null; then
        die 3 "foreign inference process present; refusing (never killed)"
    fi
}

src_head=$(git -C "$SRC" rev-parse HEAD)
src_dirty=$(git -C "$SRC" status --porcelain | wc -l)
prod_sha=$(sha256sum "$SRC/build/bin/llama-bench" | awk '{print $1}')
say "source $src_head dirty=$src_dirty prod_llama_bench=$prod_sha jobs=$JOBS"

build_one() { # name targets cmake-flags...
    local name=$1 targets=$2; shift 2
    local dir=$OUT_ROOT/$name
    preflight
    [[ ! -e "$dir/bin/llama-bench" ]] || { say "$name already built; verifying only"; return 0; }
    say "configure $name: $*"
    cmake -S "$SRC" -B "$dir" -DCMAKE_BUILD_TYPE=Release \
        -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_OPENSSL=ON "$@" \
        >"$LOG_DIR/$name.configure.log" 2>&1 || die 4 "configure $name (see $LOG_DIR/$name.configure.log)"
    say "build $name targets=$targets"
    # shellcheck disable=SC2086
    nice -n 10 cmake --build "$dir" --target $targets -j"$JOBS" \
        >"$LOG_DIR/$name.build.log" 2>&1 || die 5 "build $name (see $LOG_DIR/$name.build.log)"
    "$dir/bin/llama-bench" --version >"$LOG_DIR/$name.version.txt" 2>&1 || die 6 "$name llama-bench does not run"
    grep -h -m1 -oE -- '-mcpu=[^ ]+' "$dir/ggml/src/CMakeFiles/ggml-cpu.dir/flags.make" \
        >"$LOG_DIR/$name.mcpu.txt" || die 6 "$name: cannot read ggml-cpu flags"
    grep -q 'dotprod' "$LOG_DIR/$name.mcpu.txt" || die 6 "$name: dotprod missing from -mcpu"
    sha256sum "$dir"/bin/llama-* "$dir"/bin/lib*.so* >"$LOG_DIR/$name.sha256" 2>/dev/null || true
    say "ok $name ($(cat "$LOG_DIR/$name.mcpu.txt"))"
}

COMMON=(-DGGML_NATIVE=ON -DGGML_CPU_REPACK=ON -DGGML_CPU_KLEIDIAI=OFF)
build_one tools "llama-bench llama-cli llama-server llama-quantize llama-perplexity" \
    "${COMMON[@]}" -DGGML_OPENMP=ON -DGGML_LTO=OFF
build_one noomp "llama-bench llama-cli llama-server" \
    "${COMMON[@]}" -DGGML_OPENMP=OFF -DGGML_LTO=OFF
if [[ "${PASS2_WITH_LTO:-0}" == 1 ]]; then
    build_one lto "llama-bench llama-cli llama-server" \
        "${COMMON[@]}" -DGGML_OPENMP=ON -DGGML_LTO=ON
fi

# Production tree must be untouched.
[[ "$(git -C "$SRC" rev-parse HEAD)" == "$src_head" ]] || die 6 "source HEAD changed"
[[ "$(git -C "$SRC" status --porcelain | wc -l)" == "$src_dirty" ]] || die 6 "source tree dirtied"
[[ "$(sha256sum "$SRC/build/bin/llama-bench" | awk '{print $1}')" == "$prod_sha" ]] || die 6 "production binary changed"

say "all variants built"
write_status 0 ok
