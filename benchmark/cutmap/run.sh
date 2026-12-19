#!/usr/bin/env bash
set -euo pipefail
stage="$1"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
base=build/cutmap
case "$stage" in
  prepare)
    test ! -e "$base/records"
    python3 -Bu -m unittest benchmark.cutmap.test_cutmap -v
    # The reissue uses the externally licensed technology file only at build
    # time. Pin the original bytes and never include them in the audit tree.
    mkdir -p "$base"
    export LIB="$PWD/$base/nangate.lib"
    url="$(python3 -B -c 'from benchmark.cutmap.infer import URL; print(URL)')"
    curl --fail --silent --show-error --location --retry 3 --output "$LIB" "$url"
    python3 -m venv "$base/reissue-python"
    py="$base/reissue-python/bin/python"
    "$py" -m pip install --only-binary=:all: --no-deps --require-hashes -r benchmark/cutmap/requirements-linux.txt
    "$py" -Bu -m benchmark.cutmap.issue --reissue "$base/reissue" --front
    python3 -Bu -m benchmark.cutmap.hardware fpga
    cp "$base/reissue/reissue.json" "$base/records/"
    ;;
  left|right)
    python3 -Bu -m benchmark.cutmap.hardware verify
    ;;
  *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/portability/flow.py libraries
mkdir -p "$base"
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
 -v "$PWD:/project:ro" -v "$PWD/$base:/project/$base:rw" -w /project \
 --entrypoint /bin/sh "$image" -c '
 set -eu
 yosys -V
 openroad -version
 sta -version
 python3 -V
 python3 -Bu -m benchmark.cutmap.hardware "$1"
 ' run "$stage"
git diff --exit-code
