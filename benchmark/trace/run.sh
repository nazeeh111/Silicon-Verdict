#!/usr/bin/env bash
# Only open tools and simulation data. No upload, hardware or paid inference.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
stage="$1"
test "$stage" = pilot
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
mkdir -p build/trace
python3 -B benchmark/portability/flow.py libraries
docker pull "$image"
error=0
python3 -B -u -m benchmark.trace.pilot fpga || error=1
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    -v "$PWD:/project:ro" -v "$PWD/build/trace:/project/build/trace:rw" -w /project \
    --entrypoint /bin/sh "$image" -c '
    set -eu
    yosys -V
    openroad -version
    sta -version
    python3 -V
    python3 -B -u -m benchmark.trace.pilot asic
' || error=1
git diff --exit-code
test -z "$(git status --porcelain)"
exit "$error"
