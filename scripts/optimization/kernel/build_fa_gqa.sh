#!/usr/bin/env bash
# build_fa_gqa.sh - build the GQA-grouped decode flash-attention experiment.
#
# Runs ONLY inside the transient service llama-opt-fagqa-build (as david).
# Copies ~/llama.cpp sources at the pinned commit into ~/llama-opt/src/fa-gqa
# (git worktree-free plain copy via `git archive`), patches the COPY, and builds
# llama-bench (+ test-backend-ops) with GGML_OPENMP=OFF into
# ~/llama-opt/builds/fa-gqa. The production tree and build are never written.
set -Eeuo pipefail
export LC_ALL=C TZ=UTC CCACHE_DISABLE=1 PATH=/usr/local/bin:/usr/bin:/bin

SERVICE=llama-opt-fagqa-build
WORK=/home/david/llama-opt
PROD=/home/david/llama.cpp
SRC=$WORK/src/fa-gqa
OUT=$WORK/builds/fa-gqa
KDIR=$WORK/kernel
LOG_DIR=$WORK/logs/fagqa-build/$(date -u +%Y%m%dT%H%M%SZ)

[[ "${LLAMA_OPT_CONTAINER:-}" == "$SERVICE" ]] || { echo "REFUSED: not in $SERVICE" >&2; exit 2; }
grep -q "${SERVICE}\.service" /proc/self/cgroup || { echo "REFUSED: cgroup mismatch" >&2; exit 2; }
[[ "$(id -u)" != 0 ]] || { echo "REFUSED: root" >&2; exit 2; }

mkdir -p "$LOG_DIR"
exec 9>>"$WORK/state/runner.lock"
flock -n 9 || { echo "another runner holds the lock" >&2; exit 2; }

say() { printf '%s %s\n' "$(date -u +%H:%M:%SZ)" "$*" | tee -a "$LOG_DIR/run.log" >&2; }
status() { printf '{"exit_code":%s,"reason":"%s"}\n' "$1" "$2" > "$WORK/logs/fagqa-build/STATUS.json"; }
trap 'rc=$?; [[ $rc == 0 ]] || status "$rc" "failed (see $LOG_DIR)"' EXIT

head=$(git -C "$PROD" rev-parse HEAD)
prod_sha=$(sha256sum "$PROD/build/bin/llama-bench" | awk '{print $1}')
say "source $head"

if [[ ! -d "$SRC/.copied" ]]; then
    mkdir -p "$SRC"
    git -C "$PROD" archive --format=tar "$head" | tar -x -C "$SRC"
    mkdir -p "$SRC/.copied"
    say "copied sources to $SRC"
fi
OPS=$SRC/ggml/src/ggml-cpu/ops.cpp
if ! grep -q GGML_FA_GQA_DECODE_AVAILABLE "$OPS"; then
    python3 "$KDIR/apply_fa_gqa.py" "$OPS" "$KDIR/fa_gqa_decode.inc" | tee -a "$LOG_DIR/run.log"
fi
grep -q GGML_FA_GQA_DECODE_AVAILABLE "$OPS" || { say "patch missing"; exit 5; }

say "configure"
cmake -S "$SRC" -B "$OUT" -DCMAKE_BUILD_TYPE=Release \
    -DGGML_NATIVE=ON -DGGML_CPU_REPACK=ON -DGGML_CPU_KLEIDIAI=OFF \
    -DGGML_OPENMP=OFF -DGGML_LTO=OFF -DLLAMA_OPENSSL=ON \
    -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_EXAMPLES=OFF \
    >"$LOG_DIR/configure.log" 2>&1 || { say "configure failed"; exit 4; }
say "build"
nice -n 10 cmake --build "$OUT" --target llama-bench test-backend-ops -j2 \
    >"$LOG_DIR/build.log" 2>&1 || { say "build failed"; exit 5; }

grep -h -m1 -oE -- '-mcpu=[^ ]+' "$OUT/ggml/src/CMakeFiles/ggml-cpu.dir/flags.make" | tee "$LOG_DIR/mcpu.txt"
grep -q dotprod "$LOG_DIR/mcpu.txt" || { say "dotprod missing"; exit 6; }
[[ "$(sha256sum "$PROD/build/bin/llama-bench" | awk '{print $1}')" == "$prod_sha" ]] || { say "production binary changed"; exit 6; }
[[ "$(git -C "$PROD" status --porcelain | wc -l)" == 0 ]] || { say "production tree dirtied"; exit 6; }

say "correctness: test-backend-ops FLASH_ATTN_EXT"
"$OUT/bin/test-backend-ops" test -o FLASH_ATTN_EXT -b CPU >"$LOG_DIR/test-backend-ops.log" 2>&1 \
    && say "test-backend-ops passed" || say "test-backend-ops reported failures (see log)"
tail -3 "$LOG_DIR/test-backend-ops.log" | tee -a "$LOG_DIR/run.log"

say "done"
status 0 ok
