#!/usr/bin/env python3
"""Validate Pass 1 JSONL artifacts against the exact expected shape.

Calling convention (kept deliberately small):

    pass1-validate.py llamabench <file> <shape>[,<shape>...]
    pass1-validate.py membench  <file> <expected_repetitions>

    <shape> := <n_prompt>:<n_gen>:<n_depth>

For llama-bench, the file must contain exactly one JSON object per expected
shape, matched as a multiset, and each object must report the same
n_prompt/n_gen/n_depth that was requested. The derived context length is
n_prompt + n_gen + n_depth; llama-bench does not emit an n_ctx field, so the
validator computes it and prints it for the record.

Examples:
    # generation-only 8K point: n_ctx = 0 + 512 + 7680 = 8192
    pass1-validate.py llamabench lb-8k.jsonl 0:512:7680
    # prompt-only point and a pp+tg pair
    pass1-validate.py llamabench lb-pp512.jsonl 512:0:0
    pass1-validate.py llamabench repack.jsonl 512:0:0,0:128:0

Every non-empty line must be valid JSON. A malformed line is a failure, never
a silent skip. Exit 0 on success, 1 on any mismatch or malformed artifact.
"""

import json
import sys


def fail(msg):
    print(msg, file=sys.stderr)
    return 1


def parse_shapes(text):
    shapes = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        bits = part.split(":")
        if len(bits) != 3:
            raise ValueError("bad shape '%s' (want n_prompt:n_gen:n_depth)" % part)
        try:
            shapes.append(tuple(int(b) for b in bits))
        except ValueError:
            raise ValueError("non-integer in shape '%s'" % part)
    if not shapes:
        raise ValueError("no shapes given")
    return shapes


def load_strict(path):
    """Parse every non-empty line; return list of objects or raise ValueError."""
    rows = []
    with open(path, "r", encoding="utf-8", errors="strict") as fh:
        for lineno, line in enumerate(fh, 1):
            text = line.strip()
            if not text:
                continue
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError("line %d is not valid JSON: %s" % (lineno, exc))
            if not isinstance(obj, dict):
                raise ValueError("line %d is not a JSON object" % lineno)
            rows.append((lineno, obj))
    if not rows:
        raise ValueError("no records")
    return rows


def check_llamabench(path, shape_text):
    expected = parse_shapes(shape_text)
    rows = load_strict(path)

    got = []
    for lineno, obj in rows:
        for key in ("n_prompt", "n_gen", "n_depth", "avg_ts", "samples_ts"):
            if key not in obj:
                return fail("line %d: missing field %s" % (lineno, key))
        shape = (int(obj["n_prompt"]), int(obj["n_gen"]), int(obj["n_depth"]))
        got.append(shape)
        samples = obj["samples_ts"]
        if not isinstance(samples, list) or not samples:
            return fail("line %d: samples_ts is empty" % lineno)
        for value in samples:
            if not isinstance(value, (int, float)) or value <= 0:
                return fail("line %d: non-positive samples_ts value" % lineno)
        if not isinstance(obj["avg_ts"], (int, float)) or obj["avg_ts"] <= 0:
            return fail("line %d: non-positive avg_ts" % lineno)

    if sorted(got) != sorted(expected):
        return fail("llamabench: shapes got %s expected %s"
                    % (sorted(got), sorted(expected)))

    nctx = [sum(s) for s in got]
    print("records=%d n_ctx=%s" % (len(got), ",".join(str(v) for v in nctx)))
    return 0


def check_membench(path, reps_text):
    try:
        reps = int(reps_text)
    except ValueError:
        return fail("membench: expected repetitions is not an integer")

    rows = load_strict(path)
    per = [obj for _, obj in rows if obj.get("bench") == "membench"]
    summ = [obj for _, obj in rows if obj.get("bench") == "membench_summary"]
    other = [obj for _, obj in rows
             if obj.get("bench") not in ("membench", "membench_summary")]
    if other:
        return fail("membench: %d unexpected record(s)" % len(other))
    if len(per) != reps:
        return fail("membench: repetitions=%d expected=%d" % (len(per), reps))
    if len(summ) != 1:
        return fail("membench: summary records=%d expected=1" % len(summ))

    for i, obj in enumerate(per):
        for key in ("mode", "size_mib", "threads", "passes", "bytes_moved",
                    "seconds", "gbps"):
            if key not in obj:
                return fail("membench: rep %d missing %s" % (i, key))
        if not (obj["seconds"] > 0 and obj["gbps"] > 0):
            return fail("membench: rep %d has non-positive timing" % i)
        if int(obj["passes"]) < 3:
            return fail("membench: rep %d used fewer than 3 passes" % i)

    s = summ[0]
    for key in ("mode", "size_mib", "threads", "reps", "gbps_median"):
        if key not in s:
            return fail("membench: summary missing %s" % key)
    if int(s["reps"]) != reps:
        return fail("membench: summary reps=%s expected=%d" % (s["reps"], reps))
    if not (s["gbps_median"] > 0):
        return fail("membench: non-positive median")

    print("reps=%d" % len(per))
    return 0


def main(argv):
    if len(argv) != 4:
        return fail("usage: pass1-validate.py llamabench|membench <file> <expected>")
    what, path, expected = argv[1], argv[2], argv[3]
    try:
        if what == "llamabench":
            return check_llamabench(path, expected)
        if what == "membench":
            return check_membench(path, expected)
    except (ValueError, OSError) as exc:
        return fail("%s: %s" % (what, exc))
    return fail("unknown mode: %s" % what)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
