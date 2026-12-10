#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
commit=882eca0
if [ ! -d vendor/llama.cpp/.git ]; then
  git clone --filter=blob:none https://github.com/ggml-org/llama.cpp.git vendor/llama.cpp
fi
if ! git -C vendor/llama.cpp cat-file -e "$commit^{commit}" 2>/dev/null; then
  git -C vendor/llama.cpp fetch --depth 1 origin "$commit"
fi
git -C vendor/llama.cpp checkout "$commit"
cmake -S vendor/llama.cpp -B vendor/llama.cpp/build \
  -DGGML_NATIVE=ON \
  -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_EXAMPLES=OFF \
  -DLLAMA_BUILD_SERVER=ON \
  -DCMAKE_BUILD_TYPE=Release
cmake --build vendor/llama.cpp/build --target llama-server -j "${LLAMA_JOBS:-$(nproc)}"
vendor/llama.cpp/build/bin/llama-server --version
