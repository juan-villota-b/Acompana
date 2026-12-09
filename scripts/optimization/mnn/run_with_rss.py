#!/usr/bin/env python3
"""Run one child process and record wall time plus peak RSS.

Why this exists: Debian 12 does not always ship /usr/bin/time, and bash's
builtin `time` does not report memory. One child per invocation keeps
RUSAGE_CHILDREN exact (it is not accumulated across runs).

The child inherits stdout/stderr, so the caller redirects them to a log file.
The measurement is written as JSON to $RSS_OUT (no stdout pollution).

Fields:
  exit       child exit status (negative = killed by signal -N)
  wall_s     monotonic wall clock for the child
  maxrss_kb  peak resident set size of the child, in KiB
"""

from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import time


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: run_with_rss.py <command> [args...]", file=sys.stderr)
        return 64

    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    started = time.monotonic()
    try:
        completed = subprocess.run(sys.argv[1:], check=False)
        code = completed.returncode
    except FileNotFoundError as exc:
        print(f"run_with_rss: {exc}", file=sys.stderr)
        code = 127
    wall_s = time.monotonic() - started
    peak_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    # Guard against a previous child in the same interpreter inflating the value.
    if before > peak_kb:
        peak_kb = before

    record = {
        "exit": code,
        "wall_s": round(wall_s, 3),
        "maxrss_kb": int(peak_kb),
    }
    out = os.environ.get("RSS_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as handle:
            json.dump(record, handle)
            handle.write("\n")
    return 0 if code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
