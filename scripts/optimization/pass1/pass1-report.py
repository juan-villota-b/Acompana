#!/usr/bin/env python3
"""Render results/pass1-summary.md from completed Pass 1 artifacts only.

Nothing is inferred or retried here: a point is reported only when its
manifest status is "ok" and its JSONL validates. Everything else is listed
under "Missing or failed data" with the recorded reason.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone


def read_tsv(path):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            rows.append(line.split("\t"))
    return rows


def load_jsonl(path):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def median(values):
    vals = sorted(v for v in values if isinstance(v, (int, float)))
    if not vals:
        return None
    n = len(vals)
    if n % 2:
        return vals[n // 2]
    return 0.5 * (vals[n // 2 - 1] + vals[n // 2])


def fmt(value, nd=2):
    if value is None:
        return "-"
    if isinstance(value, float):
        return ("%." + str(nd) + "f") % value
    return str(value)


def cell(value):
    text = str(value)
    return text.replace("|", "\\|")


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(cell(c) for c in row) + " |")
    return "\n".join(out)


def manifest_index(run):
    idx = {}
    for row in read_tsv(os.path.join(run, "manifest.tsv")):
        if len(row) < 8:
            continue
        idx[row[1]] = {
            "block": row[0],
            "point": row[1],
            "status": row[2],
            "rc": row[3],
            "started": row[4],
            "ended": row[5],
            "artifact": row[6],
            "reason": row[7],
        }
    return idx


def plan_rows(run):
    rows = []
    for row in read_tsv(os.path.join(run, "plan.tsv")):
        if len(row) < 3:
            continue
        rows.append({"block": row[0], "point": row[1], "required": row[2] == "1"})
    return rows


def artifact_path(run, entry):
    if not entry or not entry["artifact"]:
        return None
    path = os.path.join(run, entry["artifact"])
    return path if os.path.exists(path) else None


def llama_rows(path):
    if not path:
        return []
    return [r for r in load_jsonl(path) if "n_prompt" in r and "samples_ts" in r]


def split_pp_tg(rows):
    pp = [r for r in rows if int(r.get("n_gen", 0)) == 0 and int(r.get("n_prompt", 0)) > 0]
    tg = [r for r in rows if int(r.get("n_gen", 0)) > 0]
    return (pp[0] if pp else None), (tg[0] if tg else None)


def ts_of(row):
    if row is None:
        return None
    return median(row.get("samples_ts", []))


def point_suffix(point):
    return point.rsplit(":", 1)[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--status", default="unknown")
    ap.add_argument("--exit-code", default="-")
    ap.add_argument("--reason", default="none")
    args = ap.parse_args()

    run = args.run
    run_id = os.path.basename(run.rstrip("/"))
    idx = manifest_index(run)
    plan = plan_rows(run)

    lines = []
    add = lines.append

    mandatory = [p for p in plan if p["required"]]
    mandatory_ok = [p for p in mandatory if idx.get(p["point"], {}).get("status") == "ok"]
    optional = [p for p in plan if not p["required"]]
    optional_ok = [p for p in optional if idx.get(p["point"], {}).get("status") == "ok"]

    add("# Pass 1 summary — %s" % run_id)
    add("")
    add("**Status:** `%s` (exit code %s, reason `%s`)" % (args.status, args.exit_code, args.reason))
    add("")
    add("Data completeness: **%d/%d mandatory** points and %d/%d optional points completed."
        % (len(mandatory_ok), len(mandatory), len(optional_ok), len(optional)))
    add("")
    add("Generated %s UTC from `%s`." %
        (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), run))
    add("")

    # ---------------------------------------------------------- provenance --
    inv_before = dict((r[0], r[1]) for r in read_tsv(os.path.join(run, "inventory.before.tsv")) if len(r) >= 2)
    inv_after = dict((r[0], r[1]) for r in read_tsv(os.path.join(run, "inventory.after.tsv")) if len(r) >= 2)
    add("## Provenance")
    add("")
    add("| item | before | after |")
    add("|---|---|---|")
    for key in ("git_head", "git_describe", "git_dirty_entries", "bin_llama_bench",
                "bin_libllama", "bin_libggml_cpu", "model_big", "model_small"):
        before = inv_before.get(key, "?")
        after = inv_after.get(key, "?")
        if key.startswith("bin_") or key.startswith("model_"):
            before = before[:16] + "…" if len(before) > 16 else before
            after = after[:16] + "…" if len(after) > 16 else after
        add("| %s | `%s` | `%s` |" % (key, before, after))
    add("")
    if inv_before.get("llama_bench_version"):
        add("llama-bench build: `%s`" % inv_before["llama_bench_version"].strip())
        add("")

    # ------------------------------------------------------------ thermal --
    res = [r for r in read_tsv(os.path.join(run, "resources.tsv")) if len(r) >= 12][1:]
    temps = [int(r[4]) for r in res if r[4].lstrip("-").isdigit() and int(r[4]) > 0]
    mems = [int(r[5]) for r in res if r[5].lstrip("-").isdigit() and int(r[5]) > 0]
    swaps = [int(r[6]) for r in res if r[6].lstrip("-").isdigit() and int(r[6]) >= 0]
    freqs0 = [int(r[10]) for r in res if r[10].lstrip("-").isdigit() and int(r[10]) > 0]
    freqs4 = []
    for r in res:
        tail = r[11]
        if ":" in tail:
            f = tail.split(":", 1)[1]
            if f.lstrip("-").isdigit() and int(f) > 0:
                freqs4.append(int(f))

    add("## Thermal, memory and frequency envelope (ondemand, read-only)")
    add("")
    if temps:
        add("- CPU temperature: min %.1f C, max %.1f C (%d samples)"
            % (min(temps) / 1000.0, max(temps) / 1000.0, len(temps)))
        add("- Abort threshold 80.0 C; emergency 85.0 C; resume floor 65.0 C.")
    else:
        add("- **Temperature samples missing.**")
    if mems:
        add("- MemAvailable: min %d MiB, max %d MiB" % (min(mems), max(mems)))
    if swaps:
        add("- Swap used: min %d KiB, max %d KiB" % (min(swaps), max(swaps)))
    if freqs0:
        add("- policy0 (little) observed %d–%d MHz" % (min(freqs0) // 1000, max(freqs0) // 1000))
    if freqs4:
        add("- policy4 (big) observed %d–%d MHz" % (min(freqs4) // 1000, max(freqs4) // 1000))
    add("- Governors were never written; values above are `scaling_cur_freq` samples.")
    add("")

    # ----------------------------------------------------------- membench --
    add("## Memory benchmark (membench, gcc -O3)")
    add("")
    add("Working-set size is total footprint: `read` is one array, `triad` is three "
        "arrays of N/3 each (`a = b + 1.5*c`). Each repetition moves at least "
        "`--min-rep-ms` of traffic, so cache effects are amortised.")
    add("")
    mb = {}
    mb_failed = []
    for point, entry in idx.items():
        if not point.startswith("mb:"):
            continue
        if entry["status"] != "ok":
            mb_failed.append((point, entry["status"], entry["reason"]))
            continue
        path = artifact_path(run, entry)
        rows = [r for r in load_jsonl(path) if r.get("bench") == "membench_summary"] if path else []
        if not rows:
            mb_failed.append((point, "missing", "no summary record"))
            continue
        s = rows[0]
        mb.setdefault((int(s["size_mib"]), s["mode"]), {})[int(s["threads"])] = s["gbps_median"]

    if mb:
        for size in sorted(set(k[0] for k in mb)):
            add("### %d MiB working set" % size)
            add("")
            rows_out = []
            for threads in sorted(set(t for k in mb if k[0] == size for t in mb[k])):
                read_gbps = mb.get((size, "read"), {}).get(threads)
                triad_gbps = mb.get((size, "triad"), {}).get(threads)
                rows_out.append([threads, fmt(read_gbps), fmt(triad_gbps)])
            add(table(["threads", "read GB/s (median)", "triad GB/s (median)"], rows_out))
            add("")
    else:
        add("_No completed membench data._")
        add("")
    if mb_failed:
        add("Incomplete membench points: " + ", ".join("`%s` (%s)" % (p, s) for p, s, _ in mb_failed))
        add("")

    # ------------------------------------------------------ llama-bench ----
    add("## llama-bench baselines (LFM2.5, Q4_0, fixed t=6)")
    add("")
    add("Each depth point is one llama-bench invocation with `-p 0 -n 512 -d D "
        "-t 6 -ctk f16 -ctv f16 --repack 1 -lm auto -fa auto -r 5 -o jsonl "
        "-oe jsonl`: generation only, with the depth prefill paid once and the "
        "sequence state restored for later repetitions. `pp512` is a separate "
        "invocation (`-p 512 -n 0 -d 0`). llama-bench does not emit `n_ctx`; the "
        "harness computes `n_ctx = n_prompt + n_gen + n_depth` from the recorded "
        "fields and the validator asserts the exact triple per point.")
    add("")
    base_rows = []
    base_missing = []
    for point, entry in sorted(idx.items()):
        if not point.startswith("lb:") or entry["status"] != "ok":
            if point.startswith("lb:"):
                base_missing.append((point, entry["status"], entry["reason"]))
            continue
        rows = llama_rows(artifact_path(run, entry))
        pp, tg = split_pp_tg(rows)
        if pp is None and tg is None:
            base_missing.append((point, "missing", "no test records"))
            continue
        model = "1.2B" if ":1.2b:" in point else "350M"
        point_name = point_suffix(point)
        ref = pp if pp is not None else tg
        n_ctx = int(ref["n_prompt"]) + int(ref["n_gen"]) + int(ref["n_depth"])
        base_rows.append([
            model, point_name, n_ctx,
            fmt(ts_of(pp), 2), fmt(ts_of(tg), 2),
            int(ref["n_depth"]), int(ref.get("repack", 0)),
            ref.get("flash_attn", "?"), ref.get("load_mode", "?"),
            int(ref.get("n_threads", 0)),
        ])
    if base_rows:
        rank = {"d0": 0, "4k": 1, "8k": 2, "pp512": 3}
        base_rows.sort(key=lambda r: (r[0], rank.get(r[1], 9)))
        add(table(["model", "point", "n_ctx", "pp t/s", "tg t/s", "depth",
                   "repack", "fa", "load", "threads"], base_rows))
    else:
        add("_No completed llama-bench baseline data._")
    add("")
    if base_missing:
        add("Incomplete baseline points: " + ", ".join("`%s` (%s)" % (p, s) for p, s, _ in base_missing))
        add("")

    # ---------------------------------------------------------- screening --
    add("## Thread / affinity screening (depth 0, n=128, r=3)")
    add("")
    scr_rows = []
    for point, entry in sorted(idx.items()):
        if not point.startswith("scr:") or entry["status"] != "ok":
            continue
        rows = llama_rows(artifact_path(run, entry))
        pp, tg = split_pp_tg(rows)
        ref = pp if pp is not None else tg
        if ref is None:
            continue
        model = "1.2B" if ":1.2b:" in point else "350M"
        scr_rows.append([
            model, point_suffix(point), int(ref.get("n_threads", 0)),
            ref.get("cpu_mask", "auto"), int(ref.get("cpu_strict", 0)),
            fmt(ts_of(pp), 2), fmt(ts_of(tg), 2),
        ])
    if scr_rows:
        add(table(["model", "config", "threads", "cpu_mask", "strict",
                   "pp128 t/s", "tg128 t/s"], scr_rows))
    else:
        add("_No completed screening data (optional block, may have been skipped)._")
    add("")

    # ------------------------------------------------------------- repack --
    add("## Repack sanity (pp512 / tg128, r=3)")
    add("")
    rpk_rows = []
    for point, entry in sorted(idx.items()):
        if not point.startswith("rpk:") or entry["status"] != "ok":
            continue
        rows = llama_rows(artifact_path(run, entry))
        pp, tg = split_pp_tg(rows)
        ref = pp if pp is not None else tg
        if ref is None:
            continue
        model = "1.2B" if ":1.2b:" in point else "350M"
        rpk_rows.append([model, int(ref.get("repack", 0)),
                         fmt(ts_of(pp), 2), fmt(ts_of(tg), 2)])
    if rpk_rows:
        add(table(["model", "repack", "pp512 t/s", "tg128 t/s"], rpk_rows))
    else:
        add("_No completed repack data (optional block, may have been skipped)._")
    add("")

    # ------------------------------------------------------------- missing --
    add("## Missing or failed data")
    add("")
    problems = []
    for p in plan:
        entry = idx.get(p["point"])
        if entry is None:
            problems.append((p["block"], p["point"], "not_started",
                             "required" if p["required"] else "optional", "-"))
        elif entry["status"] != "ok":
            problems.append((p["block"], p["point"], entry["status"],
                             "required" if p["required"] else "optional",
                             entry["reason"] or "-"))
    if problems:
        add(table(["block", "point", "status", "weight", "reason"], problems))
    else:
        add("None. Every planned point completed and validated.")
    add("")

    add("## Raw artifacts")
    add("")
    add("- Run directory: `%s`" % run)
    add("- JSONL: `%s/raw/llama-bench`, `%s/raw/membench`" % (run, run))
    add("- Commands/exit status: `%s/commands.tsv`" % run)
    add("- Health/resource samples: `%s/resources.tsv`, `%s/health.log`"
        % (run, run))
    add("- Inventory: `%s/inventory.before.tsv`, `%s/inventory.after.tsv`" % (run, run))
    add("")

    text = "\n".join(lines) + "\n"
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # never lose the raw data because of the report
        sys.stderr.write("pass1-report: failed: %s\n" % exc)
        sys.exit(1)
