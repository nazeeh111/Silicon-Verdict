#!/usr/bin/env bash
# Each phase starts from a clean, fixed source side and has a distinct data run.
set -euo pipefail
stage="$1"
python3 -u benchmark/unmapped/issue.py
case "$stage" in
  prepare)
    python3 -u benchmark/unmapped/test_rewrite.py -v
    python3 -u benchmark/unmapped/test_primitives.py -v
    python3 -u benchmark/unmapped/acquire.py fpga
    ;;
  left|right)
    python3 -u benchmark/unmapped/acquire.py verify
    ;;
  *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/portability/flow.py libraries
mkdir -p build/unmapped
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
 -v "$PWD:/project:ro" -v "$PWD/build/unmapped:/project/build/unmapped:rw" -w /project \
 --entrypoint /bin/sh "$image" -c '
 set -eu
 yosys -V
 openroad -version
 sta -version
 python3 -V
 python3 -u benchmark/unmapped/acquire.py "$1"
 ' run "$stage"
git diff --exit-code
