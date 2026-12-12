#!/usr/bin/env bash
# Run from a clean project checkout on Linux x86-64.
set -euo pipefail
mode=$1
case "$mode" in
  pilot|train|prepare|evaluate) ;;
  *) echo 'unknown comparison phase' >&2; exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/portability/flow.py libraries
mkdir -p build/sv4
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/sv4:/project/build/sv4:rw" -w /project \
  --entrypoint /bin/sh "$image" -c '
  set -eu
  yosys -V
  openroad -version
  sta -version
  python3 -V
  if [ "$1" = pilot ]; then
    python3 -u benchmark/portability/flow.py "$1"
  else
    python3 -u benchmark/portability/batch.py "$1"
  fi
  ' run "$mode"
