#!/usr/bin/env bash
# Each phase runs in a fresh checkout. Do not program the abstract pin map.
set -euo pipefail
phase=$1
python3 -m benchmark.product.issue --fetch
case "$phase" in
  screen)
    python3 -m unittest benchmark.product.test_truth benchmark.product.test_ranking -v
    python3 -u -m benchmark.product.acquire logic
    stage=mapped
    ;;
  route)
    python3 -m benchmark.product.evidence --prior
    stage=placed
    ;;
  *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/portability/flow.py libraries
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/product:/project/build/product:rw" -w /project \
  --entrypoint /bin/sh "$image" -c '
  set -eu
  python3 -u -m benchmark.product.acquire "$1"
  ' run "$stage"
git diff --exit-code
