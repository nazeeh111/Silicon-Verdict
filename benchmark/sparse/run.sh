#!/usr/bin/env bash
# A disposable CPU worker builds inputs in a clean checkout. No board or shuttle access.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
python3 -B -m unittest -v benchmark.sparse.test_program benchmark.sparse.test_issue
python3 -B -m benchmark.sparse.population
case "$1" in
  map) python3 -Bu -m benchmark.sparse.engine simulate ;;
  route[0-3]|fanout-[abcd]) python3 -B -m benchmark.sparse.choices ;;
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
  python3 -u -m benchmark.sparse.engine "$1"
  ' run "$1"
git diff --exit-code
test -z "$(git status --porcelain)"
