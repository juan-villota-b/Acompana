#!/usr/bin/env python3
"""Render the MNN vs llama.cpp comparison from a finished campaign directory.

The campaign is organised by phase, and every measurement carries a
machine-readable case file, so the report never has to guess from filenames:

  results/<RUN_ID>/
    mnn/screen/*.case.json
    mnn/primary/*.case.json
    mnn/comparison/*.case.json
    llamacpp/screen/*.case.json
    llamacpp/primary/*.case.json
    llamacpp/comparison/*.case.json
    selection.json

Phases:
  screen      4/6/8 threads, pp2048+tg128  (n_ctx 2176)
  primary     pp7680 + tg512               (n_ctx 8192, exact 8K)
  comparison  pp8192 + tg128               (n_ctx 8320, secondary)

The primary exact-8K workload and the n_ctx=8320 comparison are printed in
separate sections on purpose. They are not interchangeable.

Metrics:
  prefill tok/s, decode tok/s, TTFT = pp / prefill_tps (bench-level, excludes
  HTTP and first-token sampling), peak RSS from ru_maxrss.

Usage:
  python3 compare_results.py --run-dir ~/llama-opt/mnn/results/<RUN_ID>
  python3 compare_results.py --run-dir ... --out comparison.md
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def siblings(case_path: Path) -> tuple[Path, Path]:
    result = case_path.with_name(case_path.name.replace(".case.json", ".json"))
    meta = case_path.with_name(case_path.name.replace(".case.json", ".meta.json"))
    return result, meta


def read_meta(path: Path) -> dict:
    data = load(path)
    return data if isinstance(data, dict) else {}


def read_speeds(case: dict, result: Path) -> tuple[float | None, float | None]:
    data = load(result)
    if data is None:
        return None, None
    if case["runtime"] == "mnn":
        for row in data.get("results", []):
            if row.get("type") == "prefill_and_decode":
                return float(row.get("prefill_tps", 0) or 0), float(row.get("decode_tps", 0) or 0)
        return None, None
    if not isinstance(data, list) or not data:
        return None, None
    value = float(data[0].get("avg_ts", 0) or 0)
    if case["metric"] == "prefill":
        return value, None
    if case["metric"] == "decode":
        return None, value
    return None, None


def collect(run_dir: Path) -> list[dict]:
    rows: dict[tuple, dict] = {}
    for case_path in sorted(run_dir.rglob("*.case.json")):
        case = load(case_path)
        if not isinstance(case, dict):
            continue
        if case.get("metric") == "coldstart":
            continue
        result, meta_path = siblings(case_path)
        if not result.exists():
            continue
        prefill, decode = read_speeds(case, result)
        if prefill is None and decode is None:
            continue
        meta = read_meta(meta_path)
        key = (case["phase"], case["runtime"], case["model"], int(case["pp"]), int(case["threads"]))
        entry = rows.setdefault(
            key,
            {
                "phase": case["phase"],
                "runtime": case["runtime"],
                "model": case["model"],
                "pp": int(case["pp"]),
                "tg": int(case["tg"]),
                "n_ctx": int(case["n_ctx"]),
                "threads": int(case["threads"]),
                "prefill": None,
                "decode": None,
                "rss_mb": None,
                "wall_s": None,
                "case": case["case"],
            },
        )
        if int(case["tg"]) > 0:
            entry["tg"] = int(case["tg"])
            entry["n_ctx"] = int(case["n_ctx"])
        if prefill is not None:
            entry["prefill"] = prefill
        if decode is not None:
            entry["decode"] = decode
        if meta.get("maxrss_kb"):
            entry["rss_mb"] = max(entry["rss_mb"] or 0, meta["maxrss_kb"] / 1024)
        if case["runtime"] == "mnn" and meta.get("wall_s") is not None:
            entry["wall_s"] = float(meta["wall_s"])
    return sorted(rows.values(), key=lambda r: (r["phase"], r["runtime"], r["model"], r["pp"], r["threads"]))


def fmt(value, digits: int = 2, suffix: str = "") -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}{suffix}"


def table(rows: list[dict]) -> str:
    lines = [
        "| Runtime | Model | Threads | pp | tg | n_ctx | Prefill tok/s | Decode tok/s | TTFT s | Peak RSS MiB | Wall s |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        ttft = row["pp"] / row["prefill"] if row["prefill"] else None
        lines.append(
            "| {runtime} | {model} | {threads} | {pp} | {tg} | {nctx} | {prefill} | {decode} | {ttft} | {rss} | {wall} |".format(
                runtime="MNN" if row["runtime"] == "mnn" else "llama.cpp",
                model=row["model"],
                threads=row["threads"],
                pp=row["pp"],
                tg=row["tg"],
                nctx=row["n_ctx"],
                prefill=fmt(row["prefill"]),
                decode=fmt(row["decode"]),
                ttft=fmt(ttft),
                rss=fmt(row["rss_mb"], 0),
                wall=fmt(row["wall_s"], 1),
            )
        )
    return "\n".join(lines)


def ratios(mnn: list[dict], llama: list[dict]) -> str:
    lines = [
        "| Prompt | Baseline | MNN/llama prefill | MNN/llama decode | MNN/llama RSS |",
        "|---:|---|---:|---:|---:|",
    ]
    for row in mnn:
        candidates = [base for base in llama if base["pp"] == row["pp"]]
        if not candidates:
            continue
        base = next((c for c in candidates if c["model"] == "qad"), candidates[0])
        pre = row["prefill"] / base["prefill"] if row["prefill"] and base["prefill"] else None
        dec = row["decode"] / base["decode"] if row["decode"] and base["decode"] else None
        rss = row["rss_mb"] / base["rss_mb"] if row["rss_mb"] and base["rss_mb"] else None
        lines.append(
            f"| {row['pp']} | {base['model']} | {fmt(pre, 2, '×')} | {fmt(dec, 2, '×')} | {fmt(rss, 2, '×')} |"
        )
    return "\n".join(lines)


def selection_section(run_dir: Path) -> str:
    data = load(run_dir / "selection.json")
    if not isinstance(data, dict):
        return "_selection.json not found; run select_threads.py after screening._"
    lines = [
        "| Runtime | Model | Best decode thread | Best prefill thread | Selected | Decode t/s | Prefill t/s |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    mnn = data.get("mnn")
    if isinstance(mnn, dict):
        lines.append(
            f"| MNN | {mnn.get('model', 'HQQ4')} | {mnn.get('best_decode_thread')} | "
            f"{mnn.get('best_prefill_thread')} | {mnn.get('selected_thread')} | "
            f"{mnn.get('decode_tps')} | {mnn.get('prefill_tps')} |"
        )
    for model, entry in (data.get("llamacpp") or {}).items():
        lines.append(
            f"| llama.cpp | {model} | {entry.get('best_decode_thread')} | "
            f"{entry.get('best_prefill_thread')} | {entry.get('selected_thread')} | "
            f"{entry.get('decode_tps')} | {entry.get('prefill_tps')} |"
        )
    lines.append("")
    lines.append(f"Rule: {data.get('rule', 'not recorded')}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    run_dir = args.run_dir.expanduser()
    if not run_dir.is_dir():
        print(f"not a directory: {run_dir}", file=sys.stderr)
        return 2

    rows = collect(run_dir)
    if not rows:
        print(f"no results found under {run_dir}", file=sys.stderr)
        return 2

    screen = [r for r in rows if r["phase"] == "screen"]
    primary = [r for r in rows if r["phase"] == "primary"]
    comparison = [r for r in rows if r["phase"] == "comparison"]

    def split(rows: list[dict]) -> tuple[list[dict], list[dict]]:
        return [r for r in rows if r["runtime"] == "mnn"], [r for r in rows if r["runtime"] == "llamacpp"]

    parts = [
        f"# MNN vs llama.cpp — LFM2.5-1.2B-Instruct ({run_dir.name})",
        "",
        "## 1. Thread screening (pp2048 + tg128, n_ctx 2176)",
        "",
        table(screen) if screen else "_no screening data_",
        "",
        "## 2. Selected thread counts",
        "",
        selection_section(run_dir),
        "",
        "## 3. Primary exact 8K (pp7680 + tg512, n_ctx 8192)",
        "",
        table(primary) if primary else "_no primary data_",
        "",
        "### Ratios (primary)",
        "",
        ratios(*split(primary)) if primary else "_no primary data_",
        "",
        "## 4. Secondary comparison (pp8192 + tg128, n_ctx 8320) — not the primary 8K",
        "",
        table(comparison) if comparison else "_no comparison data_",
        "",
        "### Ratios (secondary)",
        "",
        ratios(*split(comparison)) if comparison else "_no comparison data_",
        "",
        "## Definitions and caveats",
        "",
        "- Screening exists to choose a thread count with data, not to assume 8 threads. The same rule",
        "  (best decode, ties -> lower thread count) is applied to both runtimes and recorded in selection.json.",
        "- The primary workload is pp7680 + tg512 at n_ctx 8192. The n_ctx 8320 rows are a separate,",
        "  secondary comparison (pp8192 + tg128) and must not be quoted as the primary 8K result.",
        "- MNN rows come from `llm_bench -pg pp,tg` at the selected thread count, precision low, memory low,",
        "  mmap on, KV quantization off, flash attention on. `-pg` decodes from the prefill KV.",
        "- llama.cpp rows come from `llama-bench -p pp` plus `-d pp -n tg` at the same selected thread count,",
        "  with `-fa on`. Peak RSS for llama.cpp is the max of its prefill and decode runs.",
        "- TTFT is pp / prefill_tps; it excludes HTTP and the first-token sampling step.",
        "- MNN runs `OP_ENCODER_NUMBER` tuning before timing and forces `dynamic_option=8` for prompts",
        "  longer than 300 tokens; both are part of MNN as shipped.",
        "- MNN allocates `max_all_tokens` (8448 for both 8K configurations), so its RSS capacity is slightly",
        "  larger than llama.cpp's exact n_ctx=8192 allocation.",
        "",
    ]
    text = "\n".join(parts)
    if args.out:
        args.out.expanduser().write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
