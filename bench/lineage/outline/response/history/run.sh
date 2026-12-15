#!/usr/bin/env bash
# Reuse the two pinned programs. No netlist or layout change is permitted here.
set -euo pipefail
stage=bench.lineage.outline.response.history.probe
python3 -u -m "$stage" setup --fetch
python3 -u -m "$stage" instrumented --sta build/timing-tools/bin/sta
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/project:ro" -v "$PWD/build/openrcx:/project/build/openrcx:rw" -w /project \
  --entrypoint /bin/sh "$image" -c 'exec python3 -u -m bench.lineage.outline.response.history.probe image'
