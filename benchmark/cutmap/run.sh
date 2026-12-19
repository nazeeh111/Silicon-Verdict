#!/usr/bin/env bash
set -euo pipefail
stage="$1"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
base=build/cutmap
# Retain only locally generated graph data on a failure. No environment,
# HTTP response, download or tool output is added to the artifact.
progress=initialization
on_error() {
    local line=$1
    echo "::error::Cut policy stopped at $progress on line $line"
    if [ -s "$base/reissue/reissue.json" ]; then
        mkdir -p "$base/records"
        cp "$base/reissue/reissue.json" "$base/records/"
    fi
}
trap 'on_error $LINENO' ERR
trial() {
    local title="$1"
    shift
    progress="$title"
    echo "::notice::Starting $title"
    "$@" 2>&1 | tee "$base/$title.log" || {
        # Fixed program exceptions and short traceback frames only.
        grep -E '^(ValueError:|RuntimeError:|TypeError:|AssertionError:|ImportError:|ModuleNotFoundError:|  File ".+benchmark/cutmap/)' "$base/$title.log" | tail -n 6 | tr -cd '[:alnum:] ._\n/:,=-' | cut -c1-190 | sed 's/^/::error::/' || true
        return 1
    }
}
mkdir -p "$base"
case "$stage" in
  prepare)
    test ! -e "$base/records"
    trial controls python3 -Bu -m unittest benchmark.cutmap.test_cutmap -v
    # The reissue uses the externally licensed technology file only at build
    # time. Pin the original bytes and never include them in the audit tree.
    mkdir -p "$base"
    progress=library
    export LIB="$PWD/$base/nangate.lib"
    url="$(python3 -B -c 'from benchmark.cutmap.infer import URL; print(URL)')"
    curl --fail --silent --show-error --location --retry 3 --output "$LIB" "$url"
    progress=numpy
    python3 -m venv "$base/reissue-python"
    py="$base/reissue-python/bin/python"
    "$py" -m pip install --only-binary=:all: --no-deps --require-hashes -r benchmark/cutmap/requirements-linux.txt
    trial regeneration "$py" -Bu -m benchmark.cutmap.issue --reissue "$base/reissue" --front --both
    trial logic python3 -Bu -m benchmark.cutmap.hardware fpga
    cp "$base/reissue/reissue.json" "$base/records/"
    ;;
  left|right)
    trial verify python3 -Bu -m benchmark.cutmap.hardware verify
    ;;
  *) exit 2 ;;
esac
image=ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07
progress=technology
python3 benchmark/portability/flow.py libraries
mkdir -p "$base"
docker pull "$image"
trial physical docker run --rm --network none -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
 -v "$PWD:/project:ro" -v "$PWD/$base:/project/$base:rw" -w /project \
 --entrypoint /bin/sh "$image" -c '
 set -eu
 yosys -V
 openroad -version
 sta -version
 python3 -V
 python3 -Bu -m benchmark.cutmap.hardware "$1"
 ' run "$stage"
git diff --exit-code
