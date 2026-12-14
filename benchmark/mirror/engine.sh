#!/usr/bin/env bash
# The only writable mount is a local study build. Do not pass contributor data.
set -euo pipefail
stage=$1
case "$stage" in
    prepare) python3 -u benchmark/mirror/engine.py fpga ;;
    left|right) python3 benchmark/mirror/predict.py "$stage" ;;
    *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/portability/flow.py libraries
mkdir -p build/mirror
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/mirror:/project/build/mirror:rw" -w /project \
  --entrypoint /bin/sh "$image" -c '
  set -eu
  yosys -V
  openroad -version
  sta -version
  python3 -V
  python3 -u benchmark/mirror/engine.py "$1"
  ' run "$stage"
