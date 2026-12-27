#!/usr/bin/env bash
# Run on the existing disposable public runner. No device interface.
set -euo pipefail
task=benchmark.sparse.polarity.remaining
export PYTHONDONTWRITEBYTECODE=1
case "${1-}" in map-a|map-b|map-c) ;; *) exit 2 ;; esac
python3 -B -m "$task.population"
python3 -B -m unittest -v "$task.test_population"
python3 -Bu -m "$task.map" "$1" --simulate
python3 benchmark/portability/flow.py libraries
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/sparse:/project/build/sparse:rw" -w /project \
  --entrypoint /bin/sh "$image" -c '
  set -eu
  python3 -Bu -m benchmark.sparse.polarity.remaining.map "$1"
  ' run "$1"
git diff --exit-code
test -z "$(git status --porcelain)"
