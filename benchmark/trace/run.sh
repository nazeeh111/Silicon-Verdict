#!/usr/bin/env bash
# Only open tools and simulation data. No upload, hardware or paid inference.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
stage="$1"
case "$stage" in
    pilot) test "$#" = 1 ;;
    prior|new|evaluate) test "$#" = 2 ;;
    *) echo 'Use pilot, prior CASE, new CASE or evaluate CASE' >&2; exit 2 ;;
esac
case_id="${2-}"
invoke() {
    if test "$stage" = pilot; then
        python3 -B -u -m benchmark.trace.pilot "$1"
    else
        python3 -B -u -m benchmark.trace.batch "$1" "$stage" "$case_id"
    fi
}
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
mkdir -p build/trace
python3 -B benchmark/portability/flow.py libraries
docker pull "$image"
error=0
if test "$stage" != evaluate; then
    invoke fpga || error=1
fi
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    -v "$PWD:/project:ro" -v "$PWD/build/trace:/project/build/trace:rw" -w /project \
    --entrypoint /bin/sh "$image" -c '
    set -eu
    yosys -V
    openroad -version
    sta -version
    python3 -V
    if test "$1" = pilot; then
        python3 -B -u -m benchmark.trace.pilot asic
    else
        python3 -B -u -m benchmark.trace.batch asic "$1" "$2"
    fi
' trace "$stage" "$case_id" || error=1
git diff --exit-code
test -z "$(git status --porcelain)"
exit "$error"
