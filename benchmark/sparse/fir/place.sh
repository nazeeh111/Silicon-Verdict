#!/usr/bin/env bash
# Routing-only entry point. The mapping image, mount, timing and pin recipe
# are the ones fixed in run.sh. Only the supply port reader differs.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
case "$1" in [abcdefgh]) ;; *) exit 2 ;; esac
python3 -Bu -m benchmark.sparse.fir.frame
python3 -Bu -m unittest -v benchmark.sparse.fir.test_frame benchmark.sparse.fir.test_place
python3 -Bu -m benchmark.sparse.fir.forecast
python3 benchmark/portability/flow.py libraries
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
docker pull "$image"
mkdir -p build/sparse
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/sparse:/project/build/sparse:rw" -w /project \
  --entrypoint /bin/sh "$image" -c '
  set -eu
  python3 -u -m benchmark.sparse.fir.place "$1"
  ' run "$1"
git diff --exit-code
test -z "$(git status --porcelain)"
