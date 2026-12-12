#!/usr/bin/env bash
# Build the pinned OpenSTA source on Linux, entirely under the working tree.
set -euo pipefail
mkdir -p build/timing-tools
cd build/timing-tools
fetch_pinned() {
    local tree="$1" url="$2" commit="$3"
    test ! -e "$tree"
    git init --quiet "$tree"
    git -C "$tree" fetch --quiet --depth=1 "$url" "$commit"
    git -C "$tree" checkout --quiet --detach FETCH_HEAD
    test "$(git -C "$tree" rev-parse HEAD)" = "$commit"
}
fetch_pinned cudd https://github.com/cuddorg/cudd.git f54f533303640afd5dbe47a05ebeabb3066f2a25
fetch_pinned opensta https://github.com/The-OpenROAD-Project/OpenSTA.git e58fa374ef29a4abe9ac9f4f297631fa100abf5b
prefix="$PWD/cudd-dist"
(
    cd cudd
    autoreconf -fi
    ./configure --prefix="$prefix" --disable-shared
    make -j3
    make install
)
cmake -G Ninja -S opensta -B sta-build -DCUDD_DIR="$prefix" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS_RELEASE="-O1 -DNDEBUG"
cmake --build sta-build --target sta -j3
mkdir -p bin
cp sta-build/sta bin/sta
bin/sta -version
