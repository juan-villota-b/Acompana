#!/usr/bin/env python3
"""Generate the MNN quality prompt set from the canonical QA harness.

Single source of truth: scripts/qa_bench.py (TESTS). We reuse the same user
prompts so the MNN answers can be read next to the llama.cpp report produced by
qa_bench.py.

Two deliberate transforms:
  * Tests with a `tools` key are dropped. MNN's llm_demo has no tools parameter,
    so the tool-calling case cannot be exercised by this runtime.
  * Newlines inside a prompt become spaces. llm_demo's prompt-file mode is
    line-oriented; one prompt must be one line.

Outputs (UTF-8, LF):
  prompts/quality_prompts.tsv   id<TAB>prompt
  prompts/quality_prompts.txt   one prompt per line, same order

Usage:
  python3 gen_quality_prompts.py            # write files
  python3 gen_quality_prompts.py --check    # exit 1 if files are stale
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
QA_BENCH = HERE.parent.parent / "qa_bench.py"
OUT_DIR = HERE / "prompts"
TSV = OUT_DIR / "quality_prompts.tsv"
TXT = OUT_DIR / "quality_prompts.txt"


def load_tests():
    spec = importlib.util.spec_from_file_location("qa_bench", QA_BENCH)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {QA_BENCH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TESTS


def render(tests) -> tuple[str, str]:
    rows: list[tuple[str, str]] = []
    for test in tests:
        if "tools" in test:
            continue
        prompt = " ".join(str(test["prompt"]).splitlines()).strip()
        prompt = " ".join(prompt.split())
        rows.append((test["id"], prompt))
    if not rows:
        raise SystemExit("no prompts selected")
    tsv = "".join(f"{i}\t{p}\n" for i, p in rows)
    txt = "".join(f"{p}\n" for _, p in rows)
    return tsv, txt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    tsv, txt = render(load_tests())
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    if args.check:
        ok = True
        for path, expected in ((TSV, tsv), (TXT, txt)):
            actual = path.read_text(encoding="utf-8") if path.exists() else None
            if actual != expected:
                print(f"stale: {path}", file=sys.stderr)
                ok = False
        if not ok:
            print("run: python3 gen_quality_prompts.py", file=sys.stderr)
            return 1
        print("prompts are up to date")
        return 0

    TSV.write_text(tsv, encoding="utf-8", newline="\n")
    TXT.write_text(txt, encoding="utf-8", newline="\n")
    print(f"wrote {TSV} ({tsv.count(chr(10))} prompts)")
    print(f"wrote {TXT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
