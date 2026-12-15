#!/usr/bin/env bash
set -euo pipefail
phase="$1"
case "$phase" in
  prepare)
    python3 -u benchmark/gain/compiler.py --generate
    python3 -u benchmark/gain/panel.py check
    python3 -u benchmark/gain/panel.py fpga
    ;;
  left|right)
    python3 -u benchmark/gain/panel.py verify
    ;;
  *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/portability/flow.py libraries
mkdir -p build/gain
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
 -v "$PWD:/project:ro" -v "$PWD/build/gain:/project/build/gain:rw" -w /project \
 --entrypoint /bin/sh "$image" -c '
 set -eu
 yosys -V
 openroad -version
 sta -version
 python3 -V
 python3 -u benchmark/gain/panel.py "$1"
 ' run "$phase"
git diff --exit-code
