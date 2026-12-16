#!/usr/bin/env bash
# Reproduce a stage with the corrected reader while preserving run.sh as issued.
set -euo pipefail
phase="$1"
case "$phase" in
  map) exec bash benchmark/representation/run.sh map ;;
  base-left|base-right|names-left|names-right|order-left|order-right|both-left|both-right) ;;
  *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/representation/route_lock.py
python3 benchmark/portability/flow.py libraries
docker pull "$image"
python3 -u benchmark/representation/evidence.py map --fetch
python3 -u benchmark/representation/fixture.py verify
mkdir -p build/representation
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
 -v "$PWD:/project:ro" -v "$PWD/build/representation:/project/build/representation:rw" -w /project \
 --entrypoint /bin/sh "$image" -c '
 set -eu
 yosys -V
 openroad -version
 sta -version
 python3 -V
 python3 -u benchmark/representation/layout.py "$1"
 ' run "$phase"
git diff --exit-code
