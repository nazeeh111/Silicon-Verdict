#!/usr/bin/env bash
# Check all 48 votes offline before building one block of the union.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
case "${1-}" in a|b|c) ;; *) exit 2 ;; esac
python3 -Bu -m benchmark.sparse.polarity.remaining.audit
python3 -Bu -m benchmark.sparse.polarity.remaining.place "$1" --list
python3 benchmark/portability/flow.py libraries
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
docker pull "$image"
mkdir -p build/sparse
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/sparse:/project/build/sparse:rw" -w /project \
  --entrypoint /bin/sh "$image" -c '
  set -eu
  python3 -Bu -m benchmark.sparse.polarity.remaining.place "$1"
  ' run "$1"
git diff --exit-code
test -z "$(git status --porcelain)"
