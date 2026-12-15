#!/usr/bin/env bash
set -euo pipefail
side="$1"
stage="$2"
case "$side" in north|south) ;; *) exit 3 ;; esac
case "$stage" in
  prepare)
    python3 -u benchmark/split/test_split.py -v
    python3 -u benchmark/split/runner.py "$side" check
    python3 -u benchmark/split/runner.py "$side" fpga
    ;;
  left|right)
    python3 -u benchmark/split/runner.py "$side" verify
    ;;
  *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/portability/flow.py libraries
mkdir -p build/budget
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
 -v "$PWD:/project:ro" -v "$PWD/build/budget:/project/build/budget:rw" -w /project \
 --entrypoint /bin/sh "$image" -c '
 set -eu
 yosys -V
 openroad -version
 sta -version
 python3 -V
 python3 -u benchmark/split/runner.py "$1" "$2"
 ' run "$side" "$stage"
git diff --exit-code
