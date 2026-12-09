#!/usr/bin/env python3
"""Sequential, resumable quantization runner for LFM2.5 on the Orange Pi 4A.

Safety design (mandatory)
-------------------------
* Runs only inside the shared optimization container. `fetch`, `plan` and
  `quantize` refuse to start unless `LLAMA_OPT_CONTAINER` is set and its exact
  text occurs in `/proc/self/cgroup`. A mismatch is a hard failure.
* Writes only under `~/llama-opt/quant`. The only other paths touched are
  read-only inputs: `~/models`, `~/qa_bench.py` and the `~/llama.cpp` sources.
  It never builds anything and never uses a binary from the read-only source
  tree.
* Never overwrites, deletes or moves a model or a result. An existing output is
  validated and skipped; a mismatch aborts the run.
* Refuses to quantize from any source that is not F16/BF16/F32, so
  "requantize from Q4_0" is impossible by construction.
* Before every candidate: protected units active, no external inference or
  build process, readable CPU temperature below 80 C, enough RAM, and disk +
  inode headroom with a 2 GiB reserve.
* `llama-quantize --dry-run` first, `--max-buffer-size 256`, `nice -n 10`,
  2 threads, one candidate at a time.
* Any failure (non-zero exit, OOM, hash mismatch, unexpected tensor
  histogram/size) stops the whole run for inspection. There is no retry, no
  delete-and-retry and no fallback mode anywhere in this file.

Subcommands
-----------
  fetch      download the pinned sources/QAD/corpus (hash-verified, resumable)
  verify     hash-check everything already on disk
  inspect    dump a GGUF header summary (read-only, no container required)
  plan       dry-run pending tier candidates and print the disk budget
  quantize   run local candidates sequentially (requires --confirm)
  status     show files, candidates and free space (read-only)

Typical board sequence, executed by the orchestrator inside the container:

  python3 ~/llama-opt/quant/tools/quant_runner.py fetch
  python3 ~/llama-opt/quant/tools/quant_runner.py verify
  python3 ~/llama-opt/quant/tools/quant_runner.py plan
  python3 ~/llama-opt/quant/tools/quant_runner.py quantize --confirm

Exit codes
----------
  0 ok
  2 bad usage / manifest error
  3 missing prerequisite (binary, source, corpus)
  4 hash mismatch (files left untouched)
  5 disk or inode guard tripped
  6 output already exists (reported, not an error)
  7 llama-quantize failed
  8 source is not a 16-bit/F32 GGUF
  9 another llama-quantize is already running
 10 container guard failed
 11 preflight failed (service, activity, temperature, RAM)
 12 tier-2 evidence missing or insufficient
 13 output written but validation failed (stop for inspection)
 14 out of memory / killed during quantization
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST_PATH = HERE / "manifest.json"

CONTAINER_ENV = "LLAMA_OPT_CONTAINER"

DEFAULT_QUANTIZE = Path("~/llama-opt/builds/tools/bin/llama-quantize")
DEFAULT_ROOT = Path("~/llama-opt/quant")
RESERVE_FALLBACK = 2048 * 1024 * 1024  # 2 GiB
TEMP_FALLBACK_MC = 80000
INODE_FALLBACK = 2000
RAM_FALLBACK = 2048 * 1024 * 1024
TIER2_MIN_SPEED_RATIO = 1.05
SIZE_TOLERANCE = 0.10  # predicted vs manifest budget
FINAL_SIZE_TOLERANCE = 0.02  # written file vs predicted

GGML_TYPE_NAMES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 6: "Q5_0", 7: "Q5_1",
    8: "Q8_0", 9: "Q8_1", 10: "Q2_K", 11: "Q3_K", 12: "Q4_K", 13: "Q5_K",
    14: "Q6_K", 15: "Q8_K", 16: "IQ2_XXS", 17: "IQ2_XS", 18: "IQ3_XXS",
    19: "IQ1_S", 20: "IQ4_NL", 21: "IQ3_S", 22: "IQ2_S", 23: "IQ4_XS",
    24: "I8", 25: "I16", 26: "I32", 27: "I64", 28: "F64", 29: "IQ1_M",
    30: "BF16", 34: "TQ1_0", 35: "TQ2_0", 39: "MXFP4",
}
SCALAR = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i",
          6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}
SIXTEEN_BIT = {"F16", "BF16", "F32"}

EXIT = {
    "ok": 0, "usage": 2, "prereq": 3, "hash": 4, "disk": 5, "exists": 6,
    "quantize": 7, "source": 8, "busy": 9, "container": 10, "preflight": 11,
    "tier": 12, "unexpected": 13, "oom": 14,
}


# --------------------------------------------------------------------------
# guards and small helpers
# --------------------------------------------------------------------------
def die(msg: str, code: int = EXIT["usage"]) -> "NoReturn":
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def require_container() -> None:
    """Fail closed unless the process is inside the named optimization container."""
    marker = os.environ.get(CONTAINER_ENV, "").strip()
    if not marker:
        die(
            f"{CONTAINER_ENV} is not set. fetch/plan/quantize and every benchmark or "
            "server operation must run inside the contained board runner.",
            EXIT["container"],
        )
    try:
        cgroup = Path("/proc/self/cgroup").read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        die(f"cannot read /proc/self/cgroup ({exc}); refusing to run", EXIT["container"])
    if marker not in cgroup:
        die(
            f"{CONTAINER_ENV}={marker!r} does not occur in /proc/self/cgroup. "
            "The container marker and the cgroup must match; refusing to run.",
            EXIT["container"],
        )


def human(n: float) -> str:
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024.0 or unit == "TiB":
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TiB"


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def sha256_file(path: Path, chunk: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    read = 0
    total = path.stat().st_size
    last = 0.0
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
            read += len(block)
            now = time.time()
            if total > 256 * 1024 * 1024 and now - last > 2.0:
                print(f"  hashing {path.name}: {100.0 * read / total:5.1f}%", flush=True)
                last = now
    return h.hexdigest()


def statvfs_free(path: Path) -> tuple[int, int]:
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    st = os.statvfs(probe)
    return st.f_bavail * st.f_frsize, st.f_favail


# --------------------------------------------------------------------------
# GGUF header reader (metadata + tensor table only; never touches tensor data)
# --------------------------------------------------------------------------
def _read_exact(fh, n: int) -> bytes:
    data = fh.read(n)
    if len(data) != n:
        raise ValueError(f"truncated GGUF header (wanted {n} bytes, got {len(data)})")
    return data


def _read_string(fh) -> str:
    (n,) = struct.unpack("<Q", _read_exact(fh, 8))
    return _read_exact(fh, n).decode("utf-8", "replace")


def _read_value(fh, vtype: int):
    if vtype in SCALAR:
        fmt = SCALAR[vtype]
        return struct.unpack(fmt, _read_exact(fh, struct.calcsize(fmt)))[0]
    if vtype == 8:
        return _read_string(fh)
    if vtype == 9:
        (etype,) = struct.unpack("<I", _read_exact(fh, 4))
        (n,) = struct.unpack("<Q", _read_exact(fh, 8))
        for _ in range(n):
            _read_value(fh, etype)
        return f"<array:{etype}:{n}>"
    raise ValueError(f"unknown GGUF kv type {vtype}")


def gguf_info(path: Path) -> dict:
    with path.open("rb") as fh:
        magic = _read_exact(fh, 4)
        if magic != b"GGUF":
            raise ValueError(f"{path} is not a GGUF file (magic={magic!r})")
        (version,) = struct.unpack("<I", _read_exact(fh, 4))
        (n_tensors,) = struct.unpack("<Q", _read_exact(fh, 8))
        (n_kv,) = struct.unpack("<Q", _read_exact(fh, 8))
        meta = {}
        for _ in range(n_kv):
            key = _read_string(fh)
            (vtype,) = struct.unpack("<I", _read_exact(fh, 4))
            meta[key] = _read_value(fh, vtype)
        tensors = []
        for _ in range(n_tensors):
            name = _read_string(fh)
            (n_dims,) = struct.unpack("<I", _read_exact(fh, 4))
            dims = struct.unpack("<" + "Q" * n_dims, _read_exact(fh, 8 * n_dims))
            (ttype,) = struct.unpack("<I", _read_exact(fh, 4))
            (offset,) = struct.unpack("<Q", _read_exact(fh, 8))
            tensors.append((name, dims, ttype, offset))
    hist = Counter(GGML_TYPE_NAMES.get(t, f"type{t}") for _, _, t, _ in tensors)
    return {
        "path": str(path),
        "bytes": path.stat().st_size,
        "gguf_version": version,
        "n_tensors": n_tensors,
        "n_kv": n_kv,
        "architecture": meta.get("general.architecture"),
        "name": meta.get("general.name"),
        "file_type": meta.get("general.file_type"),
        "size_label": meta.get("general.size_label"),
        "tensor_types": dict(sorted(hist.items())),
        "has_output_weight": any(n == "output.weight" for n, _, _, _ in tensors),
        "has_token_embd": any(n == "token_embd.weight" for n, _, _, _ in tensors),
        "tensors": [(n, list(d), GGML_TYPE_NAMES.get(t, f"type{t}")) for n, d, t, _ in tensors],
    }


def assert_16bit_source(path: Path) -> dict:
    info = gguf_info(path)
    types = set(info["tensor_types"])
    bad = types - SIXTEEN_BIT
    if bad:
        die(
            f"refusing to quantize {path.name}: source contains quantized tensors "
            f"{sorted(bad)}. Only F16/BF16/F32 sources are allowed.",
            EXIT["source"],
        )
    wide = info["tensor_types"].get("BF16", 0) + info["tensor_types"].get("F16", 0)
    if wide < 90:
        die(
            f"refusing to quantize {path.name}: only {wide} 16-bit tensors, "
            "expected ~93 (this does not look like a 16-bit source)",
            EXIT["source"],
        )
    return info


# --------------------------------------------------------------------------
# runner
# --------------------------------------------------------------------------
class Runner:
    def __init__(self, args):
        self.args = args
        self.root = Path(os.path.expanduser(args.root)).resolve()
        self.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        self.files = {f["id"]: f for f in self.manifest["files"]}
        self.candidates = self.manifest["candidates"]
        preflight = self.manifest.get("preflight", {})
        disk = self.manifest.get("disk_budget", {})
        self.reserve = disk.get("reserve_bytes_during_run") or RESERVE_FALLBACK
        self.temp_limit = preflight.get("max_cpu_temp_millicelsius", TEMP_FALLBACK_MC)
        self.inode_floor = preflight.get("inode_floor", INODE_FALLBACK)
        self.ram_floor = preflight.get("min_available_ram_bytes", RAM_FALLBACK)
        self.quantize_bin = Path(os.path.expanduser(args.quantize_bin))
        self.logs = self.root / "logs"
        self.results_jsonl = self.logs / "results.jsonl"
        self._hash_cache: dict[Path, str] = {}

    # -- paths ------------------------------------------------------------
    def path_for(self, entry: dict) -> Path:
        board = entry["board_path"]
        if board.startswith("~/llama-opt/quant/"):
            return self.root / board[len("~/llama-opt/quant/"):]
        return Path(os.path.expanduser(board))

    def out_path(self, cand: dict) -> Path:
        return self.path_for({"board_path": cand["output"]})

    def cand_label(self, cand: dict) -> str:
        return f"{cand['model']}:{cand['id']}"

    def selected(self, cand: dict) -> bool:
        if int(cand.get("tier", 1)) > self.args.tier:
            return False
        if self.args.model and cand["model"] != self.args.model:
            return False
        if self.args.only:
            wanted = {x.strip() for x in self.args.only.split(",") if x.strip()}
            if cand["id"] not in wanted:
                return False
        return True

    def tier2_selected(self) -> set[str]:
        return {
            c["model"] for c in self.candidates
            if int(c.get("tier", 1)) == 2 and self.selected(c)
        }

    # -- guards -----------------------------------------------------------
    def require_tools_binary(self) -> None:
        protected = Path(os.path.expanduser("~/llama.cpp")).resolve()
        candidate = self.quantize_bin.resolve()
        if candidate == protected or protected in candidate.parents:
            die(
                "refusing to use a binary from the read-only source tree "
                f"({candidate}). Build tools out of source under "
                "~/llama-opt/builds/tools and point --quantize-bin there.",
                EXIT["prereq"],
            )
        if not self.quantize_bin.exists():
            commands = self.manifest["tools"]["build_commands"]
            die(
                f"{self.quantize_bin} is missing. The main orchestrator builds the "
                "tools out of source (never inside ~/llama.cpp):\n  "
                + "\n  ".join(commands),
                EXIT["prereq"],
            )

    def check_busy(self) -> None:
        try:
            out = subprocess.run(["pgrep", "-x", "llama-quantize"], capture_output=True, text=True)
        except FileNotFoundError:
            return
        own = str(os.getpid())
        other = [pid for pid in out.stdout.split() if pid and pid != own]
        if other:
            die(
                "another llama-quantize is already running (pids: "
                + ", ".join(other)
                + "). One candidate at a time; stop for inspection.",
                EXIT["busy"],
            )

    def read_mem_available(self) -> int:
        try:
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
        except (OSError, ValueError):
            pass
        die("cannot read MemAvailable from /proc/meminfo; refusing to run", EXIT["preflight"])
        return 0

    def max_cpu_temp(self) -> int:
        temps = []
        for zone in sorted(Path("/sys/class/thermal").glob("thermal_zone*/temp")):
            try:
                temps.append(int(zone.read_text(encoding="utf-8").strip()))
            except (OSError, ValueError):
                continue
        if not temps:
            die("no readable CPU temperature under /sys/class/thermal; refusing to run", EXIT["preflight"])
        return max(temps)

    def preflight(self, label: str, need_bytes: int = 0) -> None:
        require_container()
        pf = self.manifest["preflight"]
        for unit in pf.get("required_units", []):
            try:
                rc = subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode
            except FileNotFoundError:
                die(
                    f"[{label}] systemctl is unavailable; cannot verify protected unit "
                    f"{unit!r}. Stop for inspection.",
                    EXIT["preflight"],
                )
            if rc != 0:
                die(
                    f"[{label}] protected unit {unit!r} is not active (systemctl rc={rc}). "
                    "Stop for inspection; do not restart services from this package.",
                    EXIT["preflight"],
                )
        for name in pf.get("forbidden_process_names", []):
            try:
                out = subprocess.run(["pgrep", "-x", name], capture_output=True, text=True)
            except FileNotFoundError:
                die(f"[{label}] pgrep is unavailable; cannot check for external activity",
                    EXIT["preflight"])
            pids = [p for p in out.stdout.split() if p]
            if pids:
                die(
                    f"[{label}] external activity detected: {name} (pids: {', '.join(pids)}). "
                    "One inference/build job at a time; stop for inspection.",
                    EXIT["preflight"],
                )
        temp = self.max_cpu_temp()
        if temp >= self.temp_limit:
            die(
                f"[{label}] CPU temperature {temp / 1000:.1f} C is at or above "
                f"{self.temp_limit / 1000:.0f} C. Stop for inspection.",
                EXIT["preflight"],
            )
        ram = self.read_mem_available()
        if ram < self.ram_floor:
            die(
                f"[{label}] MemAvailable {human(ram)} is below the "
                f"{human(self.ram_floor)} floor. Stop for inspection.",
                EXIT["preflight"],
            )
        free, inodes = statvfs_free(self.root)
        if free - need_bytes < self.reserve:
            die(
                f"[{label}] disk guard: need {human(need_bytes)} + {human(self.reserve)} "
                f"reserve, only {human(free)} free",
                EXIT["disk"],
            )
        if inodes < self.inode_floor:
            die(
                f"[{label}] inode guard: {inodes} free inodes, floor is {self.inode_floor}",
                EXIT["disk"],
            )
        print(
            f"  preflight ok: temp {temp / 1000:.1f} C, RAM {human(ram)}, "
            f"disk {human(free)}, inodes {inodes}"
        )

    def require_headroom(self, path: Path, need_bytes: int) -> None:
        free, inodes = statvfs_free(path)
        if free - need_bytes < self.reserve:
            die(
                f"disk guard: {path} needs {human(need_bytes)} + {human(self.reserve)} "
                f"reserve, only {human(free)} free",
                EXIT["disk"],
            )
        if inodes < self.inode_floor:
            die(f"inode guard: {inodes} free inodes, floor is {self.inode_floor}", EXIT["disk"])

    def require_tier2_evidence(self) -> None:
        models = self.tier2_selected()
        if not models:
            return
        policy = self.manifest.get("tier_policy", {})
        min_ratio = float(policy.get("min_speed_win_ratio", TIER2_MIN_SPEED_RATIO))
        path = self.args.tier2_evidence
        if not path:
            die(
                "tier 2 is conditional: pass --tier2-evidence <json> proving that "
                "mixed-ffn-q3k has a real speed win (>= "
                f"{min_ratio:.2f}x) and acceptable quality for {', '.join(sorted(models))}.",
                EXIT["tier"],
            )
        try:
            data = json.loads(Path(os.path.expanduser(path)).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            die(f"cannot read tier-2 evidence {path}: {exc}", EXIT["tier"])
        for model in sorted(models):
            entry = (data.get("models", {}).get(model, {}) or {}).get("mixed_ffn_q3k")
            if not entry:
                die(f"tier-2 evidence has no models.{model}.mixed_ffn_q3k entry", EXIT["tier"])
            if entry.get("quality_pass") is not True:
                die(f"tier-2 evidence: {model} mixed-ffn-q3k quality_pass is not true", EXIT["tier"])
            ratio = float(entry.get("speed_win_ratio", 0) or 0)
            if ratio < min_ratio:
                die(
                    f"tier-2 evidence: {model} speed_win_ratio {ratio:.3f} < {min_ratio:.2f}; "
                    "tier 2 stays disabled",
                    EXIT["tier"],
                )
        print(f"tier-2 evidence accepted for: {', '.join(sorted(models))}")

    # -- hashing ----------------------------------------------------------
    def hash_of(self, path: Path) -> str:
        if path not in self._hash_cache:
            self._hash_cache[path] = sha256_file(path)
        return self._hash_cache[path]

    def verify_entry(self, entry: dict, quiet: bool = False) -> bool:
        path = self.path_for(entry)
        if not path.exists():
            if not quiet:
                print(f"  MISSING  {path}")
            return False
        size = path.stat().st_size
        if size != entry["bytes"]:
            print(f"  SIZE-BAD {path} ({size} != {entry['bytes']})")
            return False
        digest = self.hash_of(path)
        if digest != entry["sha256"]:
            print(f"  HASH-BAD {path}\n           {digest}\n           {entry['sha256']}")
            return False
        if not quiet:
            print(f"  ok       {path}  {human(size)}  sha256={digest[:16]}...")
        return True

    # -- dirs -------------------------------------------------------------
    def ensure_dirs(self) -> None:
        allowed = Path(os.path.expanduser("~/llama-opt/quant")).resolve()
        if self.root != allowed and allowed not in self.root.parents:
            die(
                f"write root {self.root} is outside ~/llama-opt/quant; this package "
                "never writes elsewhere",
                EXIT["usage"],
            )
        self.root.mkdir(parents=True, exist_ok=True)
        self.logs.mkdir(parents=True, exist_ok=True)

    # -- fetch ------------------------------------------------------------
    def fetch(self) -> None:
        require_container()
        self.ensure_dirs()
        for entry in self.manifest["files"]:
            if entry["role"] == "existing-baseline":
                continue
            if self.args.only:
                wanted = {x.strip() for x in self.args.only.split(",") if x.strip()}
                cand_files = {
                    c["file_id"] for c in self.candidates
                    if c.get("kind") == "official-download" and c["id"] in wanted
                }
                if entry["id"] not in wanted and entry["id"] not in cand_files:
                    continue
            dest = self.path_for(entry)
            if dest.exists():
                if self.verify_entry(entry):
                    print(f"  present  {entry['id']}")
                    continue
                die(
                    f"{dest} exists but does not match the pinned sha256. Nothing was "
                    "overwritten or deleted; stop for inspection.",
                    EXIT["hash"],
                )
            self.preflight(entry["id"], entry["bytes"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix(dest.suffix + ".part")
            print(f"fetch {entry['id']}: {entry['filename']} ({human(entry['bytes'])})")
            cmd = [
                "curl", "--fail", "--location",
                "--continue-at", "-", "--silent", "--show-error",
                "--output", str(part), entry["url"],
            ]
            rc = subprocess.run(cmd).returncode
            if rc != 0:
                die(
                    f"curl failed with exit {rc} for {entry['url']} "
                    f"(partial kept at {part}). Stop for inspection; no retry.",
                    EXIT["prereq"],
                )
            size = part.stat().st_size
            if size != entry["bytes"]:
                die(f"{part} is {size} bytes, manifest says {entry['bytes']}", EXIT["hash"])
            digest = sha256_file(part)
            if digest != entry["sha256"]:
                die(
                    f"sha256 mismatch for {entry['filename']}\n  got  {digest}\n  want "
                    f"{entry['sha256']}\n  partial kept at {part}; nothing was overwritten",
                    EXIT["hash"],
                )
            os.replace(part, dest)
            print(f"  saved    {dest}")

    # -- verify -----------------------------------------------------------
    def verify(self) -> int:
        bad = 0
        for entry in self.manifest["files"]:
            print(f"[{entry['id']}] {entry['role']}")
            if not self.verify_entry(entry):
                bad += 1
        if bad:
            print(f"\n{bad} file(s) missing or mismatched; stop for inspection", file=sys.stderr)
            return EXIT["hash"]
        print("\nall pinned files verified")
        return EXIT["ok"]

    # -- inspect ----------------------------------------------------------
    def inspect(self) -> None:
        for raw in self.args.targets:
            path = Path(os.path.expanduser(raw))
            if not path.exists():
                die(f"{path} does not exist", EXIT["prereq"])
            try:
                info = gguf_info(path)
            except Exception as exc:  # noqa: BLE001 - surface the parser message
                die(f"cannot parse {path}: {exc}", EXIT["prereq"])
            print(json.dumps({k: v for k, v in info.items() if k != "tensors"}, indent=2))
            if self.args.tensors:
                for name, dims, ttype in info["tensors"]:
                    print(f"  {name:34s} {str(dims):18s} {ttype}")

    # -- quantize helpers -------------------------------------------------
    def build_argv(self, cand: dict, src: Path, out: Path) -> list[str]:
        argv = []
        for token in cand["argv"]:
            argv.append(str(src) if token == "{src}" else str(out) if token == "{out}" else token)
        if argv and argv[-1].isdigit():
            argv[-1] = str(self.args.threads)
        return argv

    def run_quantize(self, argv: list[str], log_path: Path, dry_run: bool) -> tuple[int, str, float]:
        cmd = [
            "nice", "-n", "10", str(self.quantize_bin),
            "--max-buffer-size", str(self.args.max_buffer_mib),
        ]
        if dry_run:
            cmd.append("--dry-run")
        cmd += argv
        print("  $ " + " ".join(cmd), flush=True)
        started = time.time()
        with log_path.open("w", encoding="utf-8") as log:
            log.write("# " + " ".join(cmd) + "\n")
            log.flush()
            proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
        return proc.returncode, log_path.read_text(encoding="utf-8", errors="replace"), time.time() - started

    @staticmethod
    def parse_quant_size(text: str) -> tuple[float | None, float | None]:
        q = re.search(r"quant size\s*=\s*([0-9.]+)\s*MiB\s*\(\s*([0-9.]+)\s*BPW\)", text)
        if not q:
            return None, None
        return float(q.group(1)), float(q.group(2))

    @staticmethod
    def is_oom(rc: int, text: str) -> bool:
        return rc in (-9, 137) or bool(
            re.search(r"out of memory|bad_alloc|killed|Cannot allocate memory", text, re.I)
        )

    def validate_output(self, cand: dict, out: Path, predicted_mib: float | None) -> list[str]:
        warnings = []
        if not out.exists():
            return [f"output missing: {out}"]
        size = out.stat().st_size
        if size <= 0:
            return [f"output is empty: {out}"]
        if predicted_mib:
            predicted = predicted_mib * 1024 * 1024
            if abs(size - predicted) > FINAL_SIZE_TOLERANCE * predicted:
                warnings.append(
                    f"size {human(size)} differs from dry-run prediction "
                    f"{human(predicted)} by more than {FINAL_SIZE_TOLERANCE:.0%}"
                )
        try:
            info = gguf_info(out)
        except Exception as exc:  # noqa: BLE001
            return [f"GGUF header unreadable: {exc}"]
        if info["n_tensors"] != 148:
            warnings.append(f"unexpected tensor count {info['n_tensors']} (expected 148)")
        expected = self.manifest["expected_tensor_histograms"].get(cand["id"], {})
        if "rule" not in expected:
            for tname, count in expected.items():
                if info["tensor_types"].get(tname) != count:
                    warnings.append(
                        f"type histogram mismatch for {tname}: "
                        f"{info['tensor_types'].get(tname)} != {count}"
                    )
        else:
            if info["tensor_types"].get("F32") != 55:
                warnings.append(f"F32 count {info['tensor_types'].get('F32')} != 55")
            if info["tensor_types"].get("Q6_K") != 1:
                warnings.append("tied head is not Q6_K")
            if info["tensor_types"].get("Q4_0", 0) != 0:
                warnings.append("unexpected Q4_0 tensors in a Q3_K candidate")
        if info["has_output_weight"]:
            warnings.append("output.weight exists; model is not tied as expected")
        return warnings

    # -- plan -------------------------------------------------------------
    def plan(self) -> int:
        require_container()
        self.require_tools_binary()
        self.require_tier2_evidence()
        self.ensure_dirs()
        report = []
        total_missing = 0
        missing_sources = 0
        print(f"{'candidate':44s} {'tier':4s} {'source':8s} {'dry-run':>10s} {'budget':>10s}  out")
        for cand in self.candidates:
            if cand["kind"] != "local-quantize" or not self.selected(cand):
                continue
            src = self.path_for(self.files[cand["source_id"]])
            out = self.out_path(cand)
            if not src.exists():
                print(f"{self.cand_label(cand):44s} {cand.get('tier', 1):<4d} {'MISSING':8s} {'-':>10s} {'-':>10s}  (run fetch)")
                missing_sources += 1
                continue
            if out.exists():
                print(f"{self.cand_label(cand):44s} {cand.get('tier', 1):<4d} {'source':8s} {'exists':>10s} {'-':>10s}  {out}")
                report.append({"model": cand["model"], "candidate": cand["id"],
                               "tier": cand.get("tier", 1), "source": str(src),
                               "out": str(out), "output_exists": True})
                continue
            assert_16bit_source(src)
            self.preflight(self.cand_label(cand))
            dry_log = self.logs / f"{stamp()}-{cand['model']}-{cand['id']}-dryrun.log"
            rc, text, seconds = self.run_quantize(self.build_argv(cand, src, out), dry_log, dry_run=True)
            mib, bpw = self.parse_quant_size(text)
            if rc != 0 or mib is None:
                die(
                    f"[{self.cand_label(cand)}] dry-run failed (exit {rc}); see {dry_log}. "
                    "Stop for inspection; no retry.",
                    EXIT["quantize"],
                )
            budget_bytes = cand.get("budget_bytes", cand.get("bytes", 0))
            budget_mib = budget_bytes / 1024 / 1024
            if budget_bytes and mib > budget_mib * (1 + SIZE_TOLERANCE):
                die(
                    f"[{self.cand_label(cand)}] dry-run predicts {mib:.1f} MiB, more than "
                    f"{SIZE_TOLERANCE:.0%} above the manifest budget {budget_mib:.1f} MiB. "
                    "Stop for inspection.",
                    EXIT["unexpected"],
                )
            print(
                f"{self.cand_label(cand):44s} {cand.get('tier', 1):<4d} {'ok':8s} "
                f"{mib:10.1f} {budget_mib:10.1f}  {out}"
            )
            total_missing += int(mib * 1024 * 1024)
            report.append({
                "model": cand["model"], "candidate": cand["id"], "tier": cand.get("tier", 1),
                "source": str(src), "out": str(out), "dry_run_mib": mib,
                "dry_run_bpw": bpw, "dry_run_exit": rc,
                "dry_run_seconds": round(seconds, 1), "output_exists": False,
            })
        free, inodes = statvfs_free(self.root)
        print(
            f"\npending dry-run total: {human(total_missing)} | free: {human(free)} | "
            f"reserve: {human(self.reserve)} | margin after: {human(free - total_missing - self.reserve)} | "
            f"inodes: {inodes}"
        )
        path = self.logs / f"dryrun-{stamp()}.json"
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path}")
        if missing_sources:
            print("some sources are missing; run fetch first", file=sys.stderr)
            return EXIT["prereq"]
        if free - total_missing < self.reserve:
            print("disk budget does not fit; reduce the selected tier", file=sys.stderr)
            return EXIT["disk"]
        return EXIT["ok"]

    # -- quantize ---------------------------------------------------------
    def quantize(self) -> int:
        if not self.args.confirm:
            die("quantize writes files; re-run with --confirm (plan/dry-run are free)", EXIT["usage"])
        require_container()
        self.require_tools_binary()
        self.require_tier2_evidence()
        self.check_busy()
        self.ensure_dirs()
        verified_sources: set[Path] = set()
        for cand in self.candidates:
            if cand["kind"] != "local-quantize" or not self.selected(cand):
                continue
            label = self.cand_label(cand)
            src = self.path_for(self.files[cand["source_id"]])
            out = self.out_path(cand)
            if not src.exists():
                die(f"[{label}] source {src} missing; run fetch first. Stop for inspection.",
                    EXIT["prereq"])
            if src not in verified_sources:
                assert_16bit_source(src)
                if not self.verify_entry(self.files[cand["source_id"]], quiet=True):
                    die(
                        f"[{label}] {src} does not match the pinned sha256. "
                        "Stop for inspection; nothing was overwritten.",
                        EXIT["hash"],
                    )
                verified_sources.add(src)
            if out.exists():
                warnings = self.validate_output(cand, out, None)
                if warnings:
                    die(
                        f"[{label}] existing output {out} failed validation: "
                        + "; ".join(warnings)
                        + ". Stop for inspection; do not delete and retry.",
                        EXIT["unexpected"],
                    )
                print(f"[{label}] exists, not overwritten ({human(out.stat().st_size)})")
                self._log({"event": "skip-existing", "candidate": label, "out": str(out), "warnings": []})
                continue

            qargv = self.build_argv(cand, src, out)
            budget_bytes = cand.get("budget_bytes", cand.get("bytes", 0))
            self.preflight(label, budget_bytes)
            out.parent.mkdir(parents=True, exist_ok=True)

            dry_log = self.logs / f"{stamp()}-{cand['model']}-{cand['id']}-dryrun.log"
            print(f"[{label}] dry-run")
            rc, text, _ = self.run_quantize(qargv, dry_log, dry_run=True)
            predicted_mib, bpw = self.parse_quant_size(text)
            if rc != 0 or predicted_mib is None:
                die(
                    f"[{label}] DRY-RUN FAILED (exit {rc}); see {dry_log}. "
                    "Stop for inspection; no retry.",
                    EXIT["quantize"],
                )
            if budget_bytes and predicted_mib > (budget_bytes / 1024 / 1024) * (1 + SIZE_TOLERANCE):
                die(
                    f"[{label}] dry-run predicts {predicted_mib:.1f} MiB, more than "
                    f"{SIZE_TOLERANCE:.0%} above the manifest budget. Stop for inspection.",
                    EXIT["unexpected"],
                )
            predicted_bytes = int(predicted_mib * 1024 * 1024)
            self.require_headroom(out, predicted_bytes)
            print(f"[{label}] dry-run: {predicted_mib:.1f} MiB ({bpw:.4f} BPW)")

            real_log = self.logs / f"{stamp()}-{cand['model']}-{cand['id']}.log"
            print(f"[{label}] quantizing -> {out}")
            rc, text, seconds = self.run_quantize(qargv, real_log, dry_run=False)
            record = {
                "event": "quantize", "candidate": label, "model": cand["model"],
                "tier": cand.get("tier", 1), "source": str(src), "out": str(out),
                "exit": rc, "predicted_mib": predicted_mib, "bpw": bpw,
                "seconds": round(seconds, 1), "log": str(real_log),
                "started": datetime.now().isoformat(timespec="seconds"),
            }
            if rc != 0:
                oom = self.is_oom(rc, text)
                record["warnings"] = [f"llama-quantize exited {rc}" + (" (OOM)" if oom else "")]
                self._log(record)
                die(
                    f"[{label}] QUANTIZATION FAILED (exit {rc}{', OOM/killed' if oom else ''}); "
                    f"see {real_log}. Stop for inspection; the output is left as-is and is "
                    "not retried or deleted.",
                    EXIT["oom"] if oom else EXIT["quantize"],
                )
            warnings = self.validate_output(cand, out, predicted_mib)
            record["bytes"] = out.stat().st_size if out.exists() else None
            record["warnings"] = warnings
            self._log(record)
            if warnings:
                die(
                    f"[{label}] output written but validation failed: " + "; ".join(warnings)
                    + f". See {real_log}. Stop for inspection; do not delete and retry.",
                    EXIT["unexpected"],
                )
            print(f"[{label}] ok: {human(out.stat().st_size)} in {seconds:.0f}s")
        print("\ndone: every selected candidate passed")
        return EXIT["ok"]

    def _log(self, record: dict) -> None:
        record = dict(record)
        record["ts"] = datetime.now().isoformat(timespec="seconds")
        with self.results_jsonl.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    # -- status -----------------------------------------------------------
    def status(self) -> None:
        print(f"root: {self.root}")
        print(f"quantize binary: {self.quantize_bin} "
              f"({'present' if self.quantize_bin.exists() else 'MISSING'})")
        print(f"container: {CONTAINER_ENV}={os.environ.get(CONTAINER_ENV, '<unset>')} (status is read-only)")
        print("\nfiles:")
        for entry in self.manifest["files"]:
            path = self.path_for(entry)
            if not path.exists():
                print(f"  {entry['id']:22s} missing")
                continue
            size = path.stat().st_size
            ok = size == entry["bytes"]
            print(f"  {entry['id']:22s} {human(size):>10s} {'size-ok' if ok else 'SIZE-BAD'}  {path}")
        print("\ncandidates:")
        for cand in self.candidates:
            if cand["kind"] == "official-download":
                path = self.path_for(self.files[cand["file_id"]])
                state = "present" if path.exists() else "missing"
            else:
                path = self.out_path(cand)
                state = "present" if path.exists() else "-"
            print(f"  {self.cand_label(cand):34s} t{cand.get('tier', 1)} {state:8s} "
                  f"{human(path.stat().st_size) if path.exists() else '':>10s}  {path}")
        free, inodes = statvfs_free(self.root)
        print(f"\nfree: {human(free)}  inodes: {inodes}  reserve: {human(self.reserve)}")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sequential LFM2.5 quantization runner (preparation lane).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="board work root (default: ~/llama-opt/quant)")
    parser.add_argument("--quantize-bin", default=str(DEFAULT_QUANTIZE),
                        help="llama-quantize from ~/llama-opt/builds/tools/bin (never the source tree)")
    parser.add_argument("--threads", type=int, default=2, help="llama-quantize worker threads (default: 2)")
    parser.add_argument("--max-buffer-mib", type=int, default=256,
                        help="llama-quantize --max-buffer-size in MiB (default: 256)")
    parser.add_argument("--model", choices=["lfm25-1.2b", "lfm25-350m"], help="restrict to one model family")
    parser.add_argument("--only", default="", help="comma-separated candidate ids or file ids")
    parser.add_argument("--tier", type=int, choices=[1, 2], default=1,
                        help="1 = default set; 2 = conditional Q3_K candidates (needs evidence)")
    parser.add_argument("--tier2-evidence", default="",
                        help="JSON proving mixed-ffn-q3k speed win and quality (required with --tier 2)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("fetch", help="download pinned sources/QAD/corpus with sha256 verification")
    sub.add_parser("verify", help="hash-check every pinned file present on disk")
    sub.add_parser("status", help="show files, candidates and free space (read-only)")
    sub.add_parser("plan", help="dry-run pending tier candidates and print the disk budget")
    p_inspect = sub.add_parser("inspect", help="dump a GGUF header summary (read-only)")
    p_inspect.add_argument("targets", nargs="+", help="GGUF file(s)")
    p_inspect.add_argument("--tensors", action="store_true", help="also print every tensor name/type")
    p_quant = sub.add_parser("quantize", help="run pending candidates sequentially")
    p_quant.add_argument("--confirm", action="store_true", help="required: actually write files")

    args = parser.parse_args(argv)
    runner = Runner(args)

    if args.command == "fetch":
        runner.fetch()
        return EXIT["ok"]
    if args.command == "verify":
        return runner.verify()
    if args.command == "status":
        runner.status()
        return EXIT["ok"]
    if args.command == "plan":
        return runner.plan()
    if args.command == "inspect":
        runner.inspect()
        return EXIT["ok"]
    if args.command == "quantize":
        return runner.quantize()
    die(f"unknown command {args.command!r}")
    return EXIT["usage"]


if __name__ == "__main__":
    raise SystemExit(main())
