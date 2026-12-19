#!/usr/bin/env bash
set -euo pipefail
test "$#" = 1
export PYTHONDONTWRITEBYTECODE=1
image="$(python3 -B -c 'from benchmark.trace.eda import IMAGE; print(IMAGE)')"
python3 -B -u -m benchmark.trace.diode "$1" --prepare --fetch
python3 -B benchmark/portability/flow.py libraries
docker pull "$image"
docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    -v "$PWD:/project:ro" -v "$PWD/build/trace:/project/build/trace:rw" -w /project \
    --entrypoint /bin/sh "$image" -c 'python3 -B -u -m benchmark.trace.diode "$1"' check "$1"
git diff --exit-code
test -z "$(git status --porcelain)"
