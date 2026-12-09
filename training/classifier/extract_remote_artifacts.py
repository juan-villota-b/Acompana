#!/usr/bin/env python3
"""Extract selected files from a Kaggle `_output_.zip` using HTTP range requests.

Kaggle sometimes packages the whole /kaggle/working tree (including ~100k crops)
into a single `_output_.zip`. Downloading it is unnecessary when only
`artifacts/` is needed. This script reads the ZIP central directory remotely and
downloads only the selected members.

Run with the Kaggle CLI Python:
    /home/juan-david/.espressif/tools/python/v5.4.4/venv/bin/python \
        training/classifier/extract_remote_artifacts.py --prefix artifacts/
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import io
import json
import shutil
import zipfile
from pathlib import Path

import requests

kaggle_api = importlib.import_module("kaggle.api.kaggle_api_extended")


class HttpRangeFile(io.RawIOBase):
    """Minimal seekable file over HTTP Range requests, with a chunk cache."""

    def __init__(self, url: str, size: int, chunk_size: int = 4 << 20):
        super().__init__()
        self.url = url
        self.size = size
        self.chunk_size = chunk_size
        self.pos = 0
        self._cache = b""
        self._cache_start = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            new = offset
        elif whence == io.SEEK_CUR:
            new = self.pos + offset
        elif whence == io.SEEK_END:
            new = self.size + offset
        else:
            raise ValueError(f"invalid whence {whence}")
        if new < 0:
            raise ValueError("negative seek")
        self.pos = new
        return self.pos

    def _fetch(self, start: int, length: int) -> bytes:
        end = min(start + length, self.size) - 1
        if end < start:
            return b""
        response = requests.get(
            self.url,
            headers={"Range": f"bytes={start}-{end}"},
            timeout=300,
        )
        if response.status_code != 206:
            raise RuntimeError(f"se esperaba 206, llegó {response.status_code} para rango {start}-{end}")
        data = response.content
        expected = end - start + 1
        if len(data) != expected:
            raise RuntimeError(f"rango {start}-{end}: {len(data)} bytes != {expected}")
        return data

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size - self.pos
        if n == 0 or self.pos >= self.size:
            return b""
        n = min(n, self.size - self.pos)
        cache_end = self._cache_start + len(self._cache)
        if not (self._cache_start <= self.pos and self.pos + n <= cache_end):
            # Align the request to chunk_size to make sequential ZIP reads cheap.
            start = (self.pos // self.chunk_size) * self.chunk_size
            length = max(self.chunk_size, (self.pos - start) + n)
            self._cache = self._fetch(start, length)
            self._cache_start = start
        offset = self.pos - self._cache_start
        data = self._cache[offset : offset + n]
        self.pos += len(data)
        return data

    def readinto(self, buffer) -> int:
        data = self.read(len(buffer))
        buffer[: len(data)] = data
        return len(data)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kernel", default="juandavid03/acompana-clasificador-billetes")
    parser.add_argument("--path", default="training/classifier/artifacts")
    parser.add_argument("--prefix", default="artifacts/")
    parser.add_argument("--output-name", default="_output_.zip")
    parser.add_argument("--list-only", action="store_true")
    args = parser.parse_args()

    owner, slug = args.kernel.split("/", 1)
    target = Path(args.path)
    target.mkdir(parents=True, exist_ok=True)

    api = kaggle_api.KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        request = kaggle_api.ApiListKernelSessionOutputRequest()
        request.user_name = owner
        request.kernel_slug = slug
        api._set_paging(request, 200, None)
        response = client.kernels.kernels_api_client.list_kernel_session_output(request)
        files = {item.file_name: item for item in (response.files or [])}
        if args.output_name not in files:
            print(f"no se encontró {args.output_name}; archivos: {sorted(files)}")
            return 2
        item = files[args.output_name]

        probe = requests.get(item.url, headers={"Range": "bytes=0-0"}, timeout=60)
        content_range = probe.headers.get("Content-Range", "")
        total = int(content_range.rsplit("/", 1)[-1]) if "/" in content_range else 0
        print(f"{args.output_name}: {total / 1e9:.3f} GB")

        remote = HttpRangeFile(item.url, total)
        with zipfile.ZipFile(remote) as archive:
            names = archive.namelist()
            selected = [name for name in names if name.startswith(args.prefix)]
            print(f"entradas del zip: {len(names)}; seleccionadas: {len(selected)}")
            for name in selected:
                print(f"  {name} ({archive.getinfo(name).file_size} bytes)")
            if args.list_only:
                return 0 if selected else 2
            extracted = []
            for name in selected:
                out = target / Path(name).name
                with archive.open(name) as source, out.open("wb") as destination:
                    shutil.copyfileobj(source, destination, length=1 << 20)
                extracted.append(
                    {
                        "name": name,
                        "path": str(out),
                        "bytes": out.stat().st_size,
                        "sha256": sha256(out),
                    }
                )
                print(f"  extraído -> {out} ({out.stat().st_size} bytes)")

    manifest = target / "extraction_manifest.json"
    manifest.write_text(json.dumps(extracted, indent=2), encoding="utf-8")
    print(f"manifest: {manifest}")
    return 0 if extracted else 2


if __name__ == "__main__":
    raise SystemExit(main())
