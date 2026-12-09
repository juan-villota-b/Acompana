#!/usr/bin/env bash
# Build the MNN LLM engine (llm_demo + llm_bench) for the LFM2.5-1.2B A/B.
#
# MUST be started by the orchestrator inside a MemoryMax-contained transient
# service. Direct SSH execution is refused: LLAMA_OPT_CONTAINER must be set and
# must appear in /proc/self/cgroup.
#
# Scope: writes only under $MNN_ROOT (default ~/llama-opt/mnn). It does not
# change the CPU governor, does not use sudo, does not touch services, and does
# not retry a failed build. A failure means inspect the log.
#
# Build parallelism: default -j1. -j2 is allowed only as a deliberate
# orchestrator override after a successful -j1 build (sentinel
# build/.jobs1-ok). There is no automatic downgrade and no automatic retry.
#
# Pinned source: MNN pull/5155 head == 4756b19d51ddeaf0a73bbc9f230dea6d930f442e
# ("[LLM:Bugfix] Fix chat template rendering and special token encoding"),
# the commit the taobao-mnn model card requires.
#
# Exit codes:
#   0  built and verified
#   2  preflight or configuration failed (arch, tools, RAM, JOBS policy)
#   3  source fetch/checkout does not match the pin
#   4  schema generation failed
#   5  cmake configure failed
#   6  cmake build failed
#   7  produced binaries failed verification
#   20 container guard failed
#   21 external inference/build activity detected
#   22 thermal abort (>= 80 C or no readable zone)
#   23 disk/inode abort
#   24 protected service not active
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_preflight.sh
source "$SCRIPT_DIR/lib_preflight.sh"

require_container

readonly REPO_URL="https://github.com/alibaba/MNN.git"
readonly PR_REF="refs/pull/5155/head"
readonly PIN_COMMIT="4756b19d51ddeaf0a73bbc9f230dea6d930f442e"
readonly MIN_DISK_MB=6144      # 6 GiB for source + build + flatc
readonly MIN_DISK_INODES=20000
readonly MIN_MEM_MB=900        # below this even -j1 is an OOM bet

MNN_ROOT="${MNN_ROOT:-$HOME/llama-opt/mnn}"
SRC_DIR="$MNN_ROOT/src/MNN"
BUILD_DIR="$MNN_ROOT/build"
LOG_DIR="$MNN_ROOT/logs"
JOBS="${JOBS:-1}"

die() {
    local code="$1"
    shift
    printf 'error: %s\n' "$*" >&2
    exit "$code"
}

mem_available_mb() {
    awk '/^MemAvailable:/ { printf "%d\n", $2 / 1024 }' /proc/meminfo
}

mkdir -p "$MNN_ROOT"/src "$MNN_ROOT"/build "$MNN_ROOT"/models "$MNN_ROOT"/configs \
         "$MNN_ROOT"/work "$MNN_ROOT"/results "$MNN_ROOT"/logs
RUN_TS="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="$LOG_DIR/build-$RUN_TS.log"
exec > >(tee -a "$LOG") 2>&1

printf '== MNN LLM build ==\n'
printf 'root:      %s\n' "$MNN_ROOT"
printf 'pin:       %s (%s)\n' "$PIN_COMMIT" "$PR_REF"
printf 'jobs:      %s\n' "$JOBS"
printf 'container: %s\n' "$LLAMA_OPT_CONTAINER"
printf 'host:      %s %s\n' "$(uname -srm)" "$(hostname)"

# ---------------------------------------------------------------- preflight
[[ "$(uname -m)" == "aarch64" ]] || die 2 "expected aarch64, got $(uname -m)"
for tool in git cmake gcc g++ python3 sha256sum systemctl; do
    command -v "$tool" >/dev/null 2>&1 || die 2 "missing tool: $tool"
done

avail_mb="$(mem_available_mb)"
printf 'mem available: %s MiB\n' "$avail_mb"
(( avail_mb >= MIN_MEM_MB )) || die 2 "only ${avail_mb} MiB available; need >= ${MIN_MEM_MB} MiB"

require_thermal_headroom
require_disk "$MNN_ROOT" "$MIN_DISK_MB" "$MIN_DISK_INODES"
check_protected_services
check_no_external_activity

[[ "$JOBS" =~ ^[12]$ ]] || die 2 "JOBS must be 1 (default) or 2 (deliberate override); got '$JOBS'"
if (( JOBS == 2 )); then
    [[ -f "$BUILD_DIR/.jobs1-ok" ]] || die 2 "JOBS=2 requires a prior successful -j1 build (missing $BUILD_DIR/.jobs1-ok)"
    printf 'note: -j2 is an explicit orchestrator override after a successful -j1 build\n'
fi

GOVERNOR="$(governor_snapshot)"
printf 'governor (recorded, not changed): %s\n' "$GOVERNOR"
printf 'gcc: %s\n' "$(gcc -dumpfullversion)"
printf 'cmake: %s\n' "$(cmake --version | awk 'NR==1 { print $3 }')"
printf 'expected duration: 60-150 min at -j1 on 8 x A55\n'

# --------------------------------------------------------------- source pin
if [[ -d "$SRC_DIR/.git" ]]; then
    printf '== updating existing checkout ==\n'
    git -C "$SRC_DIR" remote set-url origin "$REPO_URL" || die 3 "git remote set-url failed"
    git -C "$SRC_DIR" fetch --depth 1 origin "$PR_REF" || die 3 "git fetch failed"
else
    printf '== initializing shallow checkout ==\n'
    git init "$SRC_DIR" || die 3 "git init failed"
    if git -C "$SRC_DIR" remote get-url origin >/dev/null 2>&1; then
        git -C "$SRC_DIR" remote set-url origin "$REPO_URL" || die 3 "git remote set-url failed"
    else
        git -C "$SRC_DIR" remote add origin "$REPO_URL" || die 3 "git remote add failed"
    fi
    git -C "$SRC_DIR" fetch --depth 1 origin "$PR_REF" || die 3 "git fetch failed"
fi
git -C "$SRC_DIR" checkout --detach --force FETCH_HEAD || die 3 "git checkout failed"
head_sha="$(git -C "$SRC_DIR" rev-parse HEAD)"
[[ "$head_sha" == "$PIN_COMMIT" ]] || die 3 "checked out $head_sha, expected $PIN_COMMIT"
git -C "$SRC_DIR" log -1 --format='commit: %H%nsubject: %s%ndate: %cI'

# ------------------------------------------------------------ schema (flatc)
printf '== generating flatbuffer schemas ==\n'
( cd "$SRC_DIR" && ./schema/generate.sh ) || die 4 "schema/generate.sh failed"

# ------------------------------------------------------------------- build
printf '== configuring ==\n'
cmake -S "$SRC_DIR" -B "$BUILD_DIR" \
    -DCMAKE_BUILD_TYPE=Release \
    -DMNN_BUILD_LLM=ON \
    -DMNN_LOW_MEMORY=ON \
    -DMNN_SUPPORT_TRANSFORMER_FUSE=ON || die 5 "cmake configure failed"

printf '== building llm_demo + llm_bench (-j%s) ==\n' "$JOBS"
cmake --build "$BUILD_DIR" --target llm_demo llm_bench -j"$JOBS" || die 6 "build failed; inspect the log, do not retry blindly"

# ---------------------------------------------------------------- verify
printf '== verifying ==\n'
for binary in llm_demo llm_bench; do
    [[ -x "$BUILD_DIR/$binary" ]] || die 7 "missing binary: $BUILD_DIR/$binary"
done
file "$BUILD_DIR/llm_demo" | grep -q 'aarch64' || die 7 "llm_demo is not an aarch64 binary"
if ldd "$BUILD_DIR/llm_demo" 2>&1 | grep -q 'not found'; then
    ldd "$BUILD_DIR/llm_demo" || true
    die 7 "unresolved shared libraries; run from $BUILD_DIR or set LD_LIBRARY_PATH=$BUILD_DIR"
fi

INFO="$MNN_ROOT/build-info.txt"
{
    printf 'built_utc=%s\n' "$RUN_TS"
    printf 'commit=%s\n' "$head_sha"
    printf 'pr=5155\n'
    printf 'pr_ref=%s\n' "$PR_REF"
    printf 'jobs=%s\n' "$JOBS"
    printf 'container=%s\n' "$LLAMA_OPT_CONTAINER"
    printf 'governor_recorded=%s\n' "$GOVERNOR"
    printf 'gcc=%s\n' "$(gcc -dumpfullversion)"
    printf 'cmake=%s\n' "$(cmake --version | awk 'NR==1 { print $3 }')"
    printf 'flags=-DCMAKE_BUILD_TYPE=Release -DMNN_BUILD_LLM=ON -DMNN_LOW_MEMORY=ON -DMNN_SUPPORT_TRANSFORMER_FUSE=ON\n'
    printf 'binary_llm_demo_sha256=%s\n' "$(sha256sum "$BUILD_DIR/llm_demo" | awk '{ print $1 }')"
    printf 'binary_llm_bench_sha256=%s\n' "$(sha256sum "$BUILD_DIR/llm_bench" | awk '{ print $1 }')"
} > "$INFO"

if (( JOBS == 1 )); then
    touch "$BUILD_DIR/.jobs1-ok"
fi

printf '\n== done ==\n'
printf 'binaries: %s/llm_demo %s/llm_bench\n' "$BUILD_DIR" "$BUILD_DIR"
printf 'info:     %s\n' "$INFO"
printf 'log:      %s\n' "$LOG"
