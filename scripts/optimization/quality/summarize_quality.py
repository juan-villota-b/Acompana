#!/usr/bin/env python3
"""Summarize quality-gate runs (QA + long-context needle + server timings).

Usage: summarize_quality.py <run_dir> [<run_dir> ...]
Prints one markdown table row per candidate, merging runs in argument order.
"""
import json
import re
import sys
from pathlib import Path


def qa_stats(run: Path):
    out = {}
    for f in sorted((run / "qa").glob("results-*.jsonl")):
        rows = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        passed = sum(1 for r in rows if r.get("auto_check") == "PASS")
        name = re.sub(r"-\d{8}-\d{6}\.jsonl$", "", f.name[len("results-"):])
        out[name] = (passed, len(rows))
    return out


def longctx_stats(run: Path):
    out = {}
    for f in sorted((run / "longctx").glob("*-summary.json")):
        d = json.loads(f.read_text())
        model = re.sub(r"-\d{8}-\d{6}-summary\.json$", "", f.name[len("longctx-"):])
        res = d.get("results", [])
        ok = sum(1 for r in res if r.get("pass"))
        pre = {}
        dec = {}
        for r in res:
            if not r.get("pass"):
                continue
            t = r.get("timings") or {}
            if t.get("prompt_per_second") and t.get("predicted_per_second"):
                ctx = r["ctx"]
                pre.setdefault(ctx, []).append(t["prompt_per_second"])
                dec.setdefault(ctx, []).append(t["predicted_per_second"])
        avg = lambda v: (sum(v) / len(v)) if v else None
        out[model] = (ok, len(res), {c: avg(v) for c, v in pre.items()},
                      {c: avg(v) for c, v in dec.items()})
    return out


def main(argv):
    rows = []
    for arg in argv:
        run = Path(arg)
        qa, lc = qa_stats(run), longctx_stats(run)
        for model in sorted(set(qa) | set(lc)):
            p, n = qa.get(model, ("-", "-"))
            ok, tot, pre, dec = lc.get(model, ("-", "-", {}, {}))
            fmt = lambda d: " / ".join(f"{v:.1f}" for _, v in sorted(d.items())) or "-"
            rows.append(f"| {model} | {p}/{n} | {ok}/{tot} | {fmt(pre)} | {fmt(dec)} |")
    print("| candidate | QA | needle | prefill tok/s | decode tok/s |")
    print("|---|---|---|---|---|")
    print("\n".join(rows))


if __name__ == "__main__":
    main(sys.argv[1:])
