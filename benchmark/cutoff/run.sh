#!/usr/bin/env bash
set -euo pipefail
stage="$1"
case "$stage" in
  map|base-left|base-right|names-left|names-right) ;;
  *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
python3 benchmark/cutoff/freeze_cutoff.py
python3 benchmark/portability/flow.py libraries
docker pull "$image"
if [[ "$stage" == map ]];then
  python3 -u benchmark/cutoff/cohort.py --exhaustive
  python3 -u benchmark/cutoff/capture.py fpga
else
  python3 -u benchmark/cutoff/receipts_cutoff.py map --fetch
fi
mkdir -p build/cutoff
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
 -v "$PWD:/project:ro" -v "$PWD/build/cutoff:/project/build/cutoff:rw" -w /project \
 --entrypoint /bin/sh "$image" -c '
 set -eu
 yosys -V
 openroad -version
 sta -version
 python3 -V
 python3 -u benchmark/cutoff/capture.py "$1"
 ' run "$stage"
git diff --exit-code
