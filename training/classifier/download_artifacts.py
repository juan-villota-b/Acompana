#!/usr/bin/env python3
"""Download selected Kaggle kernel output files without paging the CLI log.

`kaggle kernels output --file-pattern` works, but the CLI rewrites the kernel log
on every page. This script pages the output listing directly and downloads only
matching files.

Run with the Kaggle CLI Python (the `kaggle` executable's interpreter):

    /home/juan-david/.espressif/tools/python/v5.4.4/venv/bin/python \
        training/classifier/download_artifacts.py \
        --kernel juandavid03/acompana-clasificador-billetes \
        --path training/classifier/artifacts \
        --pattern '(^|/)artifacts/'
"""
from __future__ import annotations

import argparse
import importlib
import re
from pathlib import Path

import requests

kaggle_api = importlib.import_module("kaggle.api.kaggle_api_extended")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kernel", default="juandavid03/acompana-clasificador-billetes")
    parser.add_argument("--path", default="training/classifier/artifacts")
    parser.add_argument("--pattern", default=r"(^|/)artifacts/")
    parser.add_argument("--page-size", type=int, default=200)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--list-only", action="store_true")
    args = parser.parse_args()

    owner, slug = args.kernel.split("/", 1)
    target = Path(args.path)
    target.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(args.pattern)

    api = kaggle_api.KaggleApi()
    api.authenticate()

    seen = 0
    matched = 0
    downloaded = 0
    pages = 0
    token = None
    with api.build_kaggle_client() as client:
        while True:
            request = kaggle_api.ApiListKernelSessionOutputRequest()
            request.user_name = owner
            request.kernel_slug = slug
            api._set_paging(request, args.page_size, token)
            response = client.kernels.kernels_api_client.list_kernel_session_output(request)
            pages += 1
            files = response.files or []
            print(f"page {pages}: {len(files)} files, total seen {seen + len(files)}", flush=True)
            for item in files:
                seen += 1
                name = item.file_name
                if not pattern.search(name):
                    continue
                matched += 1
                if args.list_only:
                    print(f"  MATCH {name}")
                    continue
                out = target / Path(name).name
                if out.exists() and out.stat().st_size > 0 and not args.force:
                    print(f"  keep {out} ({out.stat().st_size} bytes)", flush=True)
                    continue
                print(f"  get  {name} -> {out}", flush=True)
                with requests.get(item.url, stream=True, timeout=300) as download:
                    download.raise_for_status()
                    with out.open("wb") as handle:
                        for chunk in download.iter_content(chunk_size=1 << 20):
                            if chunk:
                                handle.write(chunk)
                downloaded += 1
                print(f"       {out.stat().st_size} bytes", flush=True)
            token = response.next_page_token
            if not token:
                break

    print(f"summary: pages={pages} files_seen={seen} matched={matched} downloaded={downloaded}")
    return 0 if matched or args.list_only else 2


if __name__ == "__main__":
    raise SystemExit(main())
