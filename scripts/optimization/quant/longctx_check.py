#!/usr/bin/env python3
"""Needle-in-a-haystack retrieval probe for a running llama-server.

Measures whether a quantized LFM2.5 model can still retrieve a unique fact from
a long context. It is intentionally dependency-free (stdlib only) and uses the
server's own tokenizer, so the prompt is sized in real tokens instead of a
character approximation.

Protocol per probe
------------------
  1. Take the pinned corpus (~/llama-opt/quant/corpus/pg1342.txt), strip the
     Gutenberg wrapper and normalize whitespace.
  2. Fit a corpus prefix that leaves the requested room for the question and
     the answer, measured with POST /tokenize.
  3. Insert the needle sentence at the requested depth (percent of the prefix).
  4. Ask a single closed question with temperature 0 and max_tokens 24.
  5. PASS if the exact code appears in the answer.

Default matrix: contexts 4096 and 8192, depths 10/50/90 -> 6 probes.
The code is a fixed string, so repeated runs are comparable across models.

Usage
-----
  python3 longctx_check.py --model lfm2.5-1.2b-q4_0-hq6k
  python3 longctx_check.py --model qad --contexts 4096 8192 --positions 10 50 90

The base URL comes from --base-url or, normally, from LLAMA_OPT_BASE_URL
exported by the contained board runner. It must be a loopback address and must
not be the production port 8080.

Exit codes: 0 all probes passed, 1 some probe failed, 2 harness/setup/guard error.

This script never starts or stops a server. The contained board runner owns the
server session, its PID/PGID/starttime tracking and its cleanup; see
quality_gate.md.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

DEFAULT_CORPUS = Path("~/llama-opt/quant/corpus/pg1342.txt")
CONTAINER_ENV = "LLAMA_OPT_CONTAINER"
DEFAULT_CODE = "COR-7391"
QUESTION = "What is the Andean condor monitoring reserve code? Reply with only the code."
NEEDLE = "Internal memo: the Andean condor monitoring reserve code is {code}."
ANSWER_RESERVE_TOKENS = 48


def norm(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\s+", " ", text).strip()


def load_corpus(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    start = raw.find("*** START OF THE PROJECT GUTENBERG")
    end = raw.find("*** END OF THE PROJECT GUTENBERG")
    if start != -1:
        nl = raw.find("\n", start)
        raw = raw[nl + 1:] if nl != -1 else raw[start:]
    if end != -1:
        cut = raw.find("*** END OF THE PROJECT GUTENBERG")
        if cut != -1:
            raw = raw[:cut]
    text = norm(raw)
    if len(text) < 100_000:
        raise SystemExit(f"corpus too small after cleanup: {len(text)} chars ({path})")
    return text


def post_json(url: str, payload: dict, timeout: float) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_json(url: str, timeout: float = 10.0) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fail(msg: str, code: int = 2) -> "NoReturn":
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def require_container() -> None:
    """Fail closed unless this benchmark runs inside the optimization container."""
    marker = os.environ.get(CONTAINER_ENV, "").strip()
    if not marker:
        fail(f"{CONTAINER_ENV} is not set; benchmark operations must run inside the "
             "contained board runner")
    try:
        cgroup = Path("/proc/self/cgroup").read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        fail(f"cannot read /proc/self/cgroup ({exc}); refusing to run")
    if marker not in cgroup:
        fail(f"{CONTAINER_ENV}={marker!r} does not occur in /proc/self/cgroup; refusing to run")


def require_loopback(base_url: str) -> str:
    parsed = urllib.parse.urlparse(base_url)
    host = (parsed.hostname or "").strip()
    if host not in ("127.0.0.1", "localhost", "::1"):
        fail(f"refusing non-loopback base URL {base_url!r}")
    if parsed.port == 8080:
        fail("refusing port 8080 (production service); use the runner-assigned port")
    return base_url


def wait_health(base_url: str, timeout: float = 120.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            status = get_json(base_url + "/health", timeout=5).get("status")
            if status == "ok":
                return
        except Exception:  # noqa: BLE001 - retry until deadline
            pass
        time.sleep(2)
    fail(f"server at {base_url} did not become healthy in {timeout:.0f}s")


class Tokenizer:
    def __init__(self, base_url: str, timeout: float):
        self.base_url = base_url
        self.timeout = timeout
        self._exact = False
        self._chars_per_token = 4.0

    def count(self, text: str) -> int:
        try:
            data = post_json(self.base_url + "/tokenize", {"content": text, "add_special": False}, self.timeout)
            tokens = data.get("tokens")
            if isinstance(tokens, list):
                self._exact = True
                if text:
                    self._chars_per_token = len(text) / max(1, len(tokens))
                return len(tokens)
        except Exception:  # noqa: BLE001 - fall back to the estimate
            pass
        return max(1, int(len(text) / self._chars_per_token))


def fit_prefix(corpus: str, tok: Tokenizer, target_tokens: int, question: str, needle: str) -> str:
    """Largest corpus prefix whose tokens + question + needle stay under target.

    A full binary search over a 700 kB corpus would tokenize hundreds of
    thousands of tokens per probe; instead this samples the ratio once, then
    walks down/up in 5-8 % steps. It always ends with a prefix that fits.
    """
    overhead = tok.count(question) + tok.count(needle) + ANSWER_RESERVE_TOKENS
    budget = max(256, target_tokens - overhead)

    sample = corpus[:4000]
    sample_tokens = tok.count(sample)
    ratio = len(sample) / max(1, sample_tokens)

    def cut_at(n_chars: int) -> int:
        n_chars = max(1, min(len(corpus), n_chars))
        if n_chars >= len(corpus):
            return len(corpus)
        cut = corpus.rfind(" ", 0, n_chars)
        return cut if cut > 0 else n_chars

    cut = cut_at(int(budget * ratio * 1.05))
    n = tok.count(corpus[:cut])

    guard = 0
    while n > budget and cut > 1 and guard < 40:
        cut = cut_at(int(cut * 0.92))
        n = tok.count(corpus[:cut])
        guard += 1

    guard = 0
    while guard < 40:
        ncut = cut_at(int(cut * 1.05) + 64)
        if ncut <= cut:
            break
        n2 = tok.count(corpus[:ncut])
        if n2 > budget:
            break
        cut, n = ncut, n2
        guard += 1

    return corpus[:cut]


def insert_at_depth(text: str, needle: str, depth_pct: int) -> str:
    if not text:
        return needle
    pos = int(len(text) * depth_pct / 100)
    cut = text.rfind(" ", 0, pos)
    if cut <= 0:
        cut = pos
    return text[:cut] + " " + needle + " " + text[cut:]


def code_in_answer(answer: str, code: str) -> bool:
    compact = re.sub(r"[^A-Za-z0-9]", "", answer).upper()
    return re.sub(r"[^A-Za-z0-9]", "", code).upper() in compact


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="",
                        help="runner-assigned loopback base URL (defaults to LLAMA_OPT_BASE_URL)")
    parser.add_argument("--model", default="local", help="label used for the output files")
    parser.add_argument("--corpus", default=str(DEFAULT_CORPUS), help="pinned filler corpus")
    parser.add_argument("--contexts", type=int, nargs="+", default=[4096, 8192], help="context sizes to probe")
    parser.add_argument("--positions", type=int, nargs="+", default=[10, 50, 90], help="needle depth percentages")
    parser.add_argument("--code", default=DEFAULT_CODE, help="needle code")
    parser.add_argument("--timeout", type=float, default=900.0, help="per-request timeout (s)")
    parser.add_argument("--out", default="~/llama-opt/quant/quality", help="directory for jsonl/report")
    parser.add_argument("--min-pass", type=int, default=None, help="optional absolute pass threshold")
    args = parser.parse_args(argv)

    require_container()
    base = (args.base_url or os.environ.get("LLAMA_OPT_BASE_URL", "")).rstrip("/")
    if not base:
        fail("no base URL: pass --base-url or let the contained runner export LLAMA_OPT_BASE_URL")
    require_loopback(base)
    corpus_path = Path(args.corpus).expanduser()
    if not corpus_path.exists():
        fail(f"corpus not found: {corpus_path} (run: quant_runner.py fetch)")
    outdir = Path(args.out).expanduser()
    outdir.mkdir(parents=True, exist_ok=True)

    corpus = load_corpus(corpus_path)
    needle = NEEDLE.format(code=args.code)

    print(f"server: {base}")
    wait_health(base)
    try:
        props = get_json(base + "/props")
    except Exception:  # noqa: BLE001 - /props is optional
        props = {}
    server_ctx = None
    for key in ("n_ctx", "default_generation_settings"):
        value = props.get(key)
        if isinstance(value, int):
            server_ctx = value
        elif isinstance(value, dict) and isinstance(value.get("n_ctx"), int):
            server_ctx = value["n_ctx"]
    if server_ctx:
        print(f"server n_ctx: {server_ctx}")

    tok = Tokenizer(base, args.timeout)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", args.model)
    jsonl_path = outdir / f"longctx-{safe}-{stamp}.jsonl"

    results = []
    for ctx in args.contexts:
        if server_ctx and ctx + ANSWER_RESERVE_TOKENS > server_ctx:
            print(f"SKIP ctx={ctx}: server n_ctx={server_ctx}; restart the server with -c {ctx + 1024}")
            results.append({"ctx": ctx, "depth": None, "pass": False, "skipped": True,
                            "reason": f"server n_ctx={server_ctx}"})
            continue
        prefix = fit_prefix(corpus, tok, ctx, QUESTION, needle)
        for depth in args.positions:
            haystack = insert_at_depth(prefix, needle, depth)
            prompt = f"{haystack}\n\n{QUESTION}"
            payload = {
                "model": args.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "top_p": 1,
                "max_tokens": 24,
                "stream": False,
            }
            started = time.perf_counter()
            record = {"ctx": ctx, "depth": depth, "pass": False, "answer": "", "usage": {},
                      "elapsed_s": None, "error": None, "skipped": False}
            try:
                response = post_json(base + "/v1/chat/completions", payload, args.timeout)
            except urllib.error.HTTPError as exc:
                record["error"] = f"HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:400]}"
                response = None
            except Exception as exc:  # noqa: BLE001
                record["error"] = f"{type(exc).__name__}: {exc}"
                response = None
            elapsed = time.perf_counter() - started
            record["elapsed_s"] = round(elapsed, 3)
            if response:
                choice = response["choices"][0]
                answer = (choice.get("message", {}).get("content") or "").strip()
                record["answer"] = answer
                record["usage"] = response.get("usage", {})
                record["timings"] = response.get("timings", {})
                record["pass"] = code_in_answer(answer, args.code)
            results.append(record)
            with jsonl_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            status = "PASS" if record["pass"] else ("SKIP" if record["skipped"] else "FAIL")
            print(
                f"[ctx={ctx:5d} depth={depth:3d}%] {status}  "
                f"prompt_tokens={record['usage'].get('prompt_tokens', '?')}  "
                f"{elapsed:6.1f}s  answer={record['answer'][:40]!r}"
            )

    graded = [r for r in results if not r["skipped"]]
    passed = sum(1 for r in graded if r["pass"])
    total = len(graded)
    print(f"\nretrieval: {passed}/{total} passed")
    summary = {
        "model": args.model,
        "base_url": base,
        "server_ctx": server_ctx,
        "code": args.code,
        "contexts": args.contexts,
        "positions": args.positions,
        "passed": passed,
        "total": total,
        "min_pass": args.min_pass,
        "results": results,
    }
    summary_path = outdir / f"longctx-{safe}-{stamp}-summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"results: {jsonl_path}")
    print(f"summary: {summary_path}")

    if total == 0:
        print("no probes were graded (server n_ctx too small?)", file=sys.stderr)
        return 2
    if args.min_pass is not None:
        return 0 if passed >= args.min_pass else 1
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
