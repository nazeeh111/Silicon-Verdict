#!/usr/bin/env bash
# Standalone CPU build for the local, public Qwen3 weight file.
set -euo pipefail
src=$1
out=$2
cmake_tool=${CMAKE:-cmake}
test "$(git -C "$src" rev-parse HEAD)" = 1579b02545274244eb159d204218d8dfab37baf0
git -C "$src" diff --exit-code HEAD -- CMakeLists.txt cmake include src ggml
test "$(shasum -a 256 benchmark/recoding/score.cpp | cut -d ' ' -f1)" = a043424b0d7a17f78112cb9e987d10843981fb9c34f71b3721c2659306d19f11
"$cmake_tool" --version
clang++ --version
"$cmake_tool" -S "$src" -B "$out" -DCMAKE_BUILD_TYPE=Release -DGGML_METAL=OFF \
 -DGGML_OPENMP=OFF -DGGML_BLAS=OFF -DGGML_ACCELERATE=ON -DGGML_NATIVE=OFF \
 -DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod+fp16 -DGGML_CCACHE=OFF \
 -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_TOOLS=OFF -DLLAMA_BUILD_COMMON=OFF \
 -DLLAMA_BUILD_SERVER=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DBUILD_SHARED_LIBS=ON
"$cmake_tool" --build "$out" --target llama -j 4
clang++ -std=c++17 -O2 -I"$src/include" -I"$src/ggml/include" benchmark/recoding/score.cpp \
 -L"$out/bin" -Wl,-rpath,"$(cd "$out/bin" && pwd)" \
 -lllama -lggml -lggml-base -lggml-cpu -o "$out/score"
shasum -a 256 "$out/score" "$out/bin/"*.dylib
