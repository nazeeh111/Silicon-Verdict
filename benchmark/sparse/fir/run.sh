#!/usr/bin/env bash
# Manual stages on disposable public CPU workers. No port or device access.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
task=benchmark.sparse.fir
python3 -B -m "$task.frame"
python3 -B -m unittest -v "$task.test_frame"
case "$1" in
  map-[abcd]) python3 -Bu -m "$task.rig" "$1" --simulate ;;
  [abcdefgh]) python3 -Bu -m "$task.forecast" ;;
  *) exit 2 ;;
esac
python3 benchmark/portability/flow.py libraries
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
docker pull "$image"
mkdir -p build/sparse
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/sparse:/project/build/sparse:rw" -w /project \
  --entrypoint /bin/sh "$image" -c '
  set -eu
  python3 -u -m benchmark.sparse.fir.rig "$1"
  ' run "$1"
git diff --exit-code
test -z "$(git status --porcelain)"
