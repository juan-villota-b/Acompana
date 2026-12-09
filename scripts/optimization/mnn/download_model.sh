#!/usr/bin/env bash
# Download and verify the official MNN build of LFM2.5-1.2B-Instruct (HQQ 4-bit).
#
# Source of truth:
#   https://huggingface.co/taobao-mnn/LFM2.5-1.2B-Instruct-MNN
# Pinned repository revision (content-addressed, not "main"):
#   b3b3d1db689724e62b68a79f4d03d5c389f915da
#
# The 633 MiB total is unavoidable: llm.mnn.weight alone is 628 MiB. The
# script is resumable (curl -C -), verifies size and SHA-256, and retries once
# from scratch when a partial file hashes wrong.
#
# No huggingface-cli, git-lfs or Python package is required. No sudo.
#
# Exit codes:
#   0  all files present and verified
#   2  preflight failed (tools, disk)
#   3  download failed after retry
#   4  checksum or size mismatch
#   22 thermal abort, 23 disk/inode abort, 24 protected service down
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_preflight.sh
source "$SCRIPT_DIR/lib_preflight.sh"

readonly MODEL_REPO="taobao-mnn/LFM2.5-1.2B-Instruct-MNN"
readonly MODEL_REV="b3b3d1db689724e62b68a79f4d03d5c389f915da"
readonly BASE_URL="https://huggingface.co/${MODEL_REPO}/resolve/${MODEL_REV}"
readonly MIN_DISK_MB=900

# name|size_bytes|sha256
readonly MANIFEST='
config.json|244|1a2f8ee07cdc8173da2fa2761761ba58eddfbd2b6968b074909e45c31f7c05f0
llm_config.json|6284|fb0756c225b661083558dd32bad082f6bbc3d681d32304aab08f624a8e6b6584
llm.mnn|943296|8e16e8ebcf2b28a4962bfa03e994ca9f9a50a503ffbf995748088ebca0b877cf
llm.mnn.json|2325554|876cf8a1e97a6ed7ab58cdd1b4aff413d430b88ced8bd4e30097116a714bccd1
llm.mnn.weight|658786306|f8060898d060ef58d0b54915544998e903b71f4d560656cf74b1fa78e3b0cc84
tokenizer.mtok|1670766|704fd135a9511a2296e981ce21255e0d5380efa0a4a082a8a4e594f139cc498f
'

die() {
    local code="$1"
    shift
    printf 'error: %s\n' "$*" >&2
    exit "$code"
}

MNN_ROOT="${MNN_ROOT:-$HOME/llama-opt/mnn}"
MODEL_DIR="$MNN_ROOT/models/LFM2.5-1.2B-Instruct-MNN"
LOG_DIR="$MNN_ROOT/logs"
mkdir -p "$MODEL_DIR" "$LOG_DIR"
RUN_TS="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="$LOG_DIR/download-model-$RUN_TS.log"
exec > >(tee -a "$LOG") 2>&1

printf '== LFM2.5-1.2B-Instruct-MNN (HQQ4) ==\n'
printf 'repo:    %s\n' "$MODEL_REPO"
printf 'rev:     %s\n' "$MODEL_REV"
printf 'target:  %s\n' "$MODEL_DIR"

command -v curl >/dev/null 2>&1 || die 2 "missing tool: curl"
command -v sha256sum >/dev/null 2>&1 || die 2 "missing tool: sha256sum"

require_thermal_headroom
require_disk "$MNN_ROOT" "$MIN_DISK_MB" 5000
check_protected_services
check_no_external_activity

actual_size() { stat -c %s "$1" 2>/dev/null || echo -1; }

verify_one() {
    local name="$1" want_size="$2" want_sha="$3" path="$MODEL_DIR/$1"
    [[ -f "$path" ]] || return 1
    local got_size got_sha
    got_size="$(actual_size "$path")"
    [[ "$got_size" == "$want_size" ]] || { printf 'size mismatch: %s (%s != %s)\n' "$name" "$got_size" "$want_size" >&2; return 1; }
    got_sha="$(sha256sum "$path" | awk '{ print $1 }')"
    [[ "$got_sha" == "$want_sha" ]] || { printf 'sha256 mismatch: %s (%s != %s)\n' "$name" "$got_sha" "$want_sha" >&2; return 1; }
    return 0
}

download_one() {
    local name="$1" want_size="$2" want_sha="$3"
    local path="$MODEL_DIR/$name"
    local url="$BASE_URL/$name"

    if verify_one "$name" "$want_size" "$want_sha"; then
        printf 'ok (cached): %s\n' "$name"
        return 0
    fi

    printf 'downloading: %s (%s bytes)\n' "$name" "$want_size"
    # -C - resumes a partial file; HF redirects to a CDN, curl follows it.
    if ! curl --fail --location --retry 5 --retry-delay 3 \
              --connect-timeout 30 --continue-at - \
              --output "$path" "$url"; then
        die 3 "curl failed for $name"
    fi

    if ! verify_one "$name" "$want_size" "$want_sha"; then
        printf 'retrying %s from scratch (partial or corrupt)\n' "$name" >&2
        rm -f -- "$path"
        curl --fail --location --retry 5 --retry-delay 3 \
             --connect-timeout 30 \
             --output "$path" "$url" || die 3 "curl retry failed for $name"
        verify_one "$name" "$want_size" "$want_sha" || die 4 "integrity check failed for $name"
    fi
    printf 'ok: %s\n' "$name"
}

while IFS='|' read -r name want_size want_sha; do
    [[ -n "$name" ]] || continue
    download_one "$name" "$want_size" "$want_sha"
done <<< "$MANIFEST"

INFO="$MODEL_DIR/DOWNLOAD-INFO.txt"
{
    printf 'repo=%s\n' "$MODEL_REPO"
    printf 'rev=%s\n' "$MODEL_REV"
    printf 'downloaded_utc=%s\n' "$RUN_TS"
    printf 'total_bytes=%s\n' "$(stat -c %s "$MODEL_DIR"/config.json "$MODEL_DIR"/llm_config.json "$MODEL_DIR"/llm.mnn "$MODEL_DIR"/llm.mnn.json "$MODEL_DIR"/llm.mnn.weight "$MODEL_DIR"/tokenizer.mtok | awk '{ s += $1 } END { print s }')"
    ( cd "$MODEL_DIR" && sha256sum config.json llm_config.json llm.mnn llm.mnn.json llm.mnn.weight tokenizer.mtok )
} > "$INFO"

printf '\n== done ==\n'
printf 'files: %s\n' "$MODEL_DIR"
printf 'info:  %s\n' "$INFO"
printf 'log:   %s\n' "$LOG"
