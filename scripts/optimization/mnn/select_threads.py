#!/usr/bin/env python3
"""Choose the benchmark thread count from the 4/6/8 screening phase.

Rule, applied identically to every runtime and model:
  selected_thread = argmax(decode_tps) among the screening thread counts
  ties -> the lower thread count (less contention, easier to reproduce)

Best-prefill thread is also recorded for transparency, but the confirmation
phase uses one thread count per runtime/model because MNN's `-pg` measures
prefill and decode in a single process. Choosing by decode is deliberate:
decode is the binding metric on this board.

Input: every *.case.json produced by the screen phases, plus the sibling result
JSON (llm_bench or llama-bench). Output: selection.json at the campaign root.

Exit codes: 0 ok, 2 no screening data, 3 incomplete thread group.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def result_for(case_path: Path) -> Path:
    return case_path.with_name(case_path.name.replace(".case.json", ".json"))


def meta_for(case_path: Path) -> Path:
    return case_path.with_name(case_path.name.replace(".case.json", ".meta.json"))


def read_speeds(case: dict, case_path: Path) -> tuple[float | None, float | None]:
    data = load(result_for(case_path))
    runtime = case["runtime"]
    metric = case["metric"]
    if runtime == "mnn":
        for row in data.get("results", []):
            if row.get("type") == "prefill_and_decode":
                return float(row.get("prefill_tps", 0) or 0), float(row.get("decode_tps", 0) or 0)
        return None, None
    if not isinstance(data, list) or not data:
        return None, None
    row = data[0]
    value = float(row.get("avg_ts", 0) or 0)
    if metric == "prefill":
        return value, None
    if metric == "decode":
        return None, value
    return None, None


def read_rss_mb(case_path: Path) -> float | None:
    path = meta_for(case_path)
    if not path.exists():
        return None
    meta = load(path)
    kb = meta.get("maxrss_kb")
    return kb / 1024 if kb else None


def collect(run_dir: Path) -> list[dict]:
    rows: list[dict] = []
    for case_path in sorted(run_dir.rglob("*.case.json")):
        case = load(case_path)
        if case.get("phase") != "screen":
            continue
        if not result_for(case_path).exists():
            continue
        prefill, decode = read_speeds(case, case_path)
        rows.append(
            {
                "runtime": case["runtime"],
                "model": case["model"],
                "threads": int(case["threads"]),
                "pp": int(case["pp"]),
                "tg": int(case["tg"]),
                "n_ctx": int(case["n_ctx"]),
                "prefill_tps": prefill,
                "decode_tps": decode,
                "rss_mb": read_rss_mb(case_path),
                "case": case["case"],
            }
        )
    return rows


def merge_groups(rows: list[dict]) -> dict[tuple[str, str, int], dict]:
    groups: dict[tuple[str, str, int], dict] = {}
    for row in rows:
        key = (row["runtime"], row["model"], row["threads"])
        entry = groups.setdefault(
            key,
            {
                "runtime": row["runtime"],
                "model": row["model"],
                "threads": row["threads"],
                "pp": row["pp"],
                "tg": row["tg"],
                "n_ctx": row["n_ctx"],
                "prefill_tps": None,
                "decode_tps": None,
                "rss_mb": None,
            },
        )
        if row["prefill_tps"] is not None:
            entry["prefill_tps"] = row["prefill_tps"]
        if row["decode_tps"] is not None:
            entry["decode_tps"] = row["decode_tps"]
        if row["tg"] > 0:
            entry["tg"] = row["tg"]
            entry["n_ctx"] = row["n_ctx"]
        if row["rss_mb"] is not None:
            entry["rss_mb"] = max(entry["rss_mb"] or 0, row["rss_mb"])
    return groups


def pick(groups: dict[tuple[str, str, int], dict]) -> dict:
    selected: dict[str, dict] = {}
    for (runtime, model, _threads), entry in groups.items():
        if entry["prefill_tps"] is None or entry["decode_tps"] is None:
            raise SystemExit(f"incomplete screening group: {runtime}/{model}/{entry['threads']}")

    by_runtime: dict[str, dict[str, list[dict]]] = {}
    for (runtime, model, _threads), entry in groups.items():
        by_runtime.setdefault(runtime, {}).setdefault(model, []).append(entry)

    for runtime, models in by_runtime.items():
        for model, entries in models.items():
            threads_present = {e["threads"] for e in entries}
            if threads_present != {4, 6, 8}:
                raise SystemExit(
                    f"incomplete 4/6/8 screen for {runtime}/{model}: got {sorted(threads_present)}"
                )

    for runtime, models in by_runtime.items():
        if runtime == "mnn":
            for model, entries in models.items():
                best_decode = max(entries, key=lambda e: (round(e["decode_tps"], 6), -e["threads"]))
                best_prefill = max(entries, key=lambda e: (round(e["prefill_tps"], 6), -e["threads"]))
                selected["mnn"] = {
                    "model": model,
                    "selected_thread": best_decode["threads"],
                    "best_decode_thread": best_decode["threads"],
                    "best_prefill_thread": best_prefill["threads"],
                    "decode_tps": round(best_decode["decode_tps"], 3),
                    "prefill_tps": round(best_decode["prefill_tps"], 3),
                    "prefill_tps_at_best_prefill_thread": round(best_prefill["prefill_tps"], 3),
                    "rss_mb": round(best_decode["rss_mb"], 1) if best_decode["rss_mb"] else None,
                }
        else:
            selected["llamacpp"] = {}
            for model, entries in models.items():
                best_decode = max(entries, key=lambda e: (round(e["decode_tps"], 6), -e["threads"]))
                best_prefill = max(entries, key=lambda e: (round(e["prefill_tps"], 6), -e["threads"]))
                selected["llamacpp"][model] = {
                    "selected_thread": best_decode["threads"],
                    "best_decode_thread": best_decode["threads"],
                    "best_prefill_thread": best_prefill["threads"],
                    "decode_tps": round(best_decode["decode_tps"], 3),
                    "prefill_tps": round(best_decode["prefill_tps"], 3),
                    "prefill_tps_at_best_prefill_thread": round(best_prefill["prefill_tps"], 3),
                    "rss_mb": round(best_decode["rss_mb"], 1) if best_decode["rss_mb"] else None,
                }
    return selected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    run_dir = args.run_dir.expanduser()
    rows = collect(run_dir)
    if not rows:
        print(f"no screening cases under {run_dir}", file=sys.stderr)
        return 2

    groups = merge_groups(rows)
    try:
        selected = pick(groups)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 3

    document = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rule": "selected_thread = argmax(decode_tps) among screening threads; ties -> lower thread count",
        "screen": sorted(
            (entry for entry in groups.values()),
            key=lambda e: (e["runtime"], e["model"], e["threads"]),
        ),
        **selected,
    }

    out = args.out or (run_dir / "selection.json")
    out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")

    for runtime, value in selected.items():
        if runtime == "mnn":
            print(
                f"MNN: selected {value['selected_thread']} threads "
                f"(decode {value['decode_tps']} t/s, prefill {value['prefill_tps']} t/s; "
                f"best prefill thread {value['best_prefill_thread']})"
            )
        else:
            for model, entry in value.items():
                print(
                    f"llama.cpp/{model}: selected {entry['selected_thread']} threads "
                    f"(decode {entry['decode_tps']} t/s, prefill {entry['prefill_tps']} t/s; "
                    f"best prefill thread {entry['best_prefill_thread']})"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
